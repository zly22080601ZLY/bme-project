"""给光点反解：从「目标相移」到「次日几点、给多久、给多少」。

对应中期汇报 3.5 节末段，按 CBTmin 坐标系重写。

时间坐标（重要）
----------------
本模块内部用**「自就寝起的小时数」**，就寝记为 0：

    睡眠段      [0, sleep_end]
    下一次就寝   24.0
    CBTmin      ~5.9（即就寝后约 6 h）

这样做是为了让「与睡眠重叠」「距就寝 3 h」这类约束只有一种解释，
不必在跨午夜的边界上反复猜测。展示用的钟点由 ``bed_clock + t`` 换算。

流程
----
1. 由分型给出目标相移 Δφ_target，并按单日上限截断
2. 以 15 min 步长枚举脉冲中点、以 30–90 min 枚举时长
3. 硬过滤：睡眠重叠 / CBTmin 邻域 / 无治疗窗 / 后移段距就寝
4. 每个候选反解剂量；反解失败或超可执行上限时一律截断到上限
5. 按 cost 排序，与「不给光」比较；好不过就不给光
6. 偏倚稳健性：σ_tau 超过 ``planner.bias_robust_width``（1.2 h）时降为维持
   模式（单日上限压到 0.25 h）
7. 偏倚弃权：最优候选按「真实 τ = 处方 τ + b」扫可行偏倚区间 [−b̂, +b̂]，
   只要存在一个 b 使真实时点落入禁光区 / 无治疗窗 / 相移方向反转，即弃权
   （与 ``bias_sensitivity`` 的重解式扫描不同，理由见 ``_bias_unstable``）
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Iterable

from ..circular import circular_distance, circular_median
from ..config import DEFAULT_CONFIG, AppConfig, bias_upper, target_cbtmin_clock
from . import prc_model as prc
from .gates import SAFE_SIGMA_H
from .modes import classify_state, three_reference_shift


# --------------------------------------------------------------------------- #
# 输入上下文
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class NightContext:
    """一次处方决策所需的全部输入（时间单位：自就寝起的小时）。"""

    cbtmin: float
    sleep_end: float
    bed_clock: float = 21.5
    """就寝的钟点（h，mod 24），仅用于显示换算。"""
    sleep_start: float = 0.0
    bedtime_next: float = 24.0
    phenotype: str = "stable"
    spread_hours: float = 0.53
    """逐夜相位估计的离散度 SD（≥7 夜），不是标准误 SE；阈值写成相对量。"""
    offset: float = 0.0
    """当前相位相对目标相位的偏移，h（正为延迟）。"""
    tau_sigma: float = 1.45
    """锚点总不确定度 σ_tau（含偏倚与随机项），h。"""
    degradation: str = "normal"
    missing_rate: float = 0.0
    """观测日历跨度内缺失夜的比例，供安全模式文案按实际触发条件生成。"""
    clinical_interlock: bool = False
    # --- v2 四状态与三参照（可选；不提供时保持 v1 行为）---
    baseline_n: int = 7
    """最近的有效夜数；< observe_min_nights 判 S0 观察（v2）。"""
    quality_grade: str | None = None
    """有效性门质量等级（A–D）；D → 冻结（v2）。"""
    drift_se: float | None = None
    """短期漂移 |d2| 的度量（与 drift_threshold_se 比较；v2）。"""
    d1: float | None = None
    d2: float | None = None
    d3: float | None = None
    """三参照差值（v2）；三者都给时 target_shift 用加权公式。"""

    def clock(self, t: float) -> float:
        """把内部时间换成钟点。"""
        return (self.bed_clock + t) % 24.0

    def clock_str(self, t: float) -> str:
        return prc.hms(self.clock(t))


@dataclass(frozen=True)
class Candidate:
    midpoint: float
    duration_min: int
    tau: float
    dose: float
    shift: float
    cost: float
    l_sleep: float

    @property
    def start(self) -> float:
        return self.midpoint - self.duration_min / 120.0

    @property
    def end(self) -> float:
        return self.midpoint + self.duration_min / 120.0


@dataclass
class Plan:
    """给 UI 与 JSON 的输出结构。"""

    date: str
    give_light: bool
    reason: str
    midpoint: float | None = None
    start: float | None = None
    end: float | None = None
    tau: float | None = None
    dose: float | None = None
    duration_min: int | None = None
    illuminance_kedi: float | None = None
    predicted_shift: float | None = None
    target_shift: float | None = None
    confidence: float = 0.0
    state: str = "S3"
    mode: str = "normal"
    constraints: list[str] = field(default_factory=list)
    alternatives: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)

    def clock_block(self, night: NightContext) -> dict[str, str] | None:
        if self.midpoint is None:
            return None
        assert self.start is not None and self.end is not None
        return {
            "start": night.clock_str(self.start),
            "end": night.clock_str(self.end),
            "midpoint": night.clock_str(self.midpoint),
        }


# --------------------------------------------------------------------------- #
# 目标相移
# --------------------------------------------------------------------------- #


def classify_tendency(
    cbtmin_clocks: Iterable[float],
    cfg: AppConfig = DEFAULT_CONFIG,
) -> str:
    """按既往 CBTmin 钟点判固有倾向：``early`` / ``typical`` / ``late``。

    用**圆周中位数**而不是均值：跨午夜的样本（23:50 与 00:10）不会被拉偏。
    只有与常态基线差超过 ``target.tendency_tolerance``（默认 0.5 h）才改档，
    否则一律按常态——避免把测量噪声当成生理倾向。

    注意输入应当是**干预前/长期**的相位样本。拿当前这一次估计去判倾向，
    等于让基线跟着患者跑，会把真正需要纠正的偏移吃掉一部分。
    """
    vals = list(cbtmin_clocks)
    if not vals:
        return "typical"
    med = circular_median(vals)
    delta = (med - cfg.target.cbtmin_clock_typical + 12.0) % 24.0 - 12.0
    if delta > cfg.target.tendency_tolerance:
        return "late"
    if delta < -cfg.target.tendency_tolerance:
        return "early"
    return "typical"


def phase_offset(
    estimated_clock: float,
    tendency: str = "typical",
    cfg: AppConfig = DEFAULT_CONFIG,
) -> float:
    """相位差 = 估计 CBTmin 钟点 − 目标基线钟点（h，正为延迟）。

    目标基线来自 ``config.TargetParams``：老年常态 03:30，自然偏早 02:45，
    自然偏晚 04:15。结果取 (-12, +12]，跨午夜也不产生歧义。

    这是「患者比基线晚多少」，所以 ``target_shift`` 要对它取反，得到
    「应该往哪个方向、移动多少」（正 = 延迟，负 = 前移）。
    """
    baseline = target_cbtmin_clock(tendency, cfg)
    return (estimated_clock - baseline + 12.0) % 24.0 - 12.0


def target_shift(night: NightContext, cfg: AppConfig = DEFAULT_CONFIG) -> tuple[float, str]:
    """由分型与偏移量给出目标相移（h，正为延迟）。

    策略优先级（汇报 3.4 节）：安全 > 碎片化 > 方向 > 幅度。
    """
    cap = cfg.planner.max_shift_per_day
    ratio = abs(night.offset) / night.spread_hours if night.spread_hours > 0 else 0.0

    if night.d1 is not None and night.d2 is not None and night.d3 is not None:
        want = three_reference_shift(night.d1, night.d2, night.d3, cfg=cfg)
        return want, (
            f"三参照加权：d1={night.d1:+.2f} d2={night.d2:+.2f} d3={night.d3:+.2f}"
            f" → 目标相移 {want:+.2f} h"
        )
    if night.phenotype in ("fragmented", "mixed"):
        return 0.0, "碎片化型：不追相位差，改用固定时间锚点重建规律"
    if ratio <= 0.4:
        return 0.0, "偏移 ≤ 0.4 离散度(SD)，判稳定，无需纠正"

    want = max(-cap, min(cap, -night.offset))
    bound = "纠正档" if ratio > 1.2 else "微调档"
    return want, f"{bound}（偏移 {ratio:.1f} 离散度(SD)），目标相移 {want:+.2f} h"


# --------------------------------------------------------------------------- #
# 候选生成与过滤
# --------------------------------------------------------------------------- #
def _l_sleep(pulse_end: float, night: NightContext) -> float:
    bed = night.bedtime_next
    while bed < pulse_end:
        bed += 24.0
    return bed - pulse_end


def _overlaps_sleep(start: float, end: float, night: NightContext, pad: float) -> bool:
    s0 = night.sleep_start - pad
    s1 = night.sleep_end + pad
    # 允许候选落在「次日」同一睡眠段：检查平移 24 h 后的重叠
    for shift in (0.0, 24.0, -24.0):
        if not (end + shift <= s0 or start + shift >= s1):
            return True
    return False


def _hard_filters(night: NightContext, cfg: AppConfig) -> tuple[list[Candidate], list[dict[str, Any]]]:
    p = cfg.planner
    step = p.grid_step_min / 60.0
    out: list[Candidate] = []
    rejected: list[dict[str, Any]] = []

    for i in range(int(round(24 / step))):
        mid = i * step
        tau = prc.wrap(mid - night.cbtmin)
        for dur in p.durations_min:
            start = mid - dur / 120.0
            end = mid + dur / 120.0
            reasons: list[str] = []

            if prc.circular_distance(tau, 0.0) < p.safety_zone:
                reasons.append("CBTmin 邻域禁光")
            if p.dead_zone[0] <= tau <= p.dead_zone[1]:
                reasons.append("无治疗窗")
            if _overlaps_sleep(start, end, night, p.sleep_padding):
                reasons.append("与睡眠重叠")
            l_sleep = _l_sleep(end, night)
            if tau > p.dead_zone[1] and l_sleep < p.delay_to_bedtime:
                reasons.append("后移段距就寝 < 3 h")
            if abs(prc.max_shift(tau, cfg.prc)) < 1e-4:
                reasons.append("该时点相移量可忽略")

            if reasons:
                rejected.append(
                    {
                        "clock": night.clock_str(mid),
                        "t": round(mid, 2),
                        "duration_min": dur,
                        "reasons": reasons,
                    }
                )
                continue
            out.append(Candidate(mid, dur, tau, 0.0, 0.0, 0.0, l_sleep))
    return out, rejected


# --------------------------------------------------------------------------- #
# 排序与出方案
# --------------------------------------------------------------------------- #
def build_plan(
    night: NightContext,
    cfg: AppConfig = DEFAULT_CONFIG,
    date: str = "",
    cbtmin_override: float | None = None,
) -> Plan:
    """生成次日方案。``cbtmin_override`` 供偏倚敏感性分析使用。"""
    if cbtmin_override is not None:
        night = replace(night, cbtmin=cbtmin_override)

    if night.clinical_interlock:
        return Plan(date=date, give_light=False, reason="S3 临床联锁生效：停光并转人工随访",
                    state="S3", mode="frozen")
    if night.baseline_n < cfg.planner.observe_min_nights:
        return Plan(date=date, give_light=False,
                    reason=f"基线建立中：有效夜 {night.baseline_n} < {cfg.planner.observe_min_nights}，暂不出方案",
                    state="S0", mode="observe")
    if night.degradation == "safe" or night.quality_grade == "D":
        # 触发只按 σ_tau（ADR-0004：缺失率不单独决定降级）；
        # 缺失率只作记录，不冒充触发条件。v2：质量 D 也冻结。
        triggers: list[str] = []
        if night.tau_sigma >= SAFE_SIGMA_H:
            triggers.append(f"σ_tau = {night.tau_sigma:.3f} h")
        if night.missing_rate > 0.5:
            triggers.append(f"缺失率 {night.missing_rate:.0%}（仅记录）")
        if night.quality_grade == "D":
            triggers.append("质量 D 级")
        why = "、".join(triggers) if triggers else "安全门触发"
        return Plan(date=date, give_light=False,
                    reason=f"安全模式：{why}，冻结处方、保留监测",
                    state="S3", mode="frozen")

    md = classify_state(
        baseline_n=night.baseline_n,
        tau_sigma=night.tau_sigma,
        quality_grade=night.quality_grade,
        drift_se=night.drift_se,
        clinical_interlock=False,
        degradation=night.degradation,
        cfg=cfg,
    )

    target, why = target_shift(night, cfg)
    if target == 0.0:
        return Plan(date=date, give_light=False, reason=why, target_shift=0.0,
                    state=md.state, mode="maintenance" if md.state == "S2" else "normal")

    # 维持钳制：σ_tau 超过 bias_robust_width（默认 1.2 h）或短期漂移 → 维持档；
    # 判据由 modes.classify_state 统一给出（与 gates.degrade 同源）。
    cap = md.cap or 0.0
    mode = "maintenance" if md.state == "S2" else "normal"
    target = max(-cap, min(cap, target))

    cands, rejected = _hard_filters(night, cfg)
    if not cands:
        return Plan(date=date, give_light=False, reason="无可行候选（全部被硬约束过滤）",
                    target_shift=target, mode=mode, rejected=rejected[:60])

    p = cfg.planner
    ranked: list[Candidate] = []
    for c in cands:
        s_max = prc.max_shift(c.tau, cfg.prc)
        want = target if (s_max > 0) == (target > 0) else 0.0
        dose = prc.inverse_dose(c.tau, want, cfg.prc) if want != 0 else 0.0
        if dose is None or dose > p.max_executable_dose:
            dose = p.max_executable_dose
        shift = prc.phase_shift(c.tau, dose, cfg.prc)
        penalty = p.mu * max(0.0, p.delay_to_bedtime - c.l_sleep)
        cost = abs(shift - target) + p.lam * dose + penalty
        ranked.append(replace(c, dose=dose, shift=shift, cost=cost))

    ranked.sort(key=lambda c: c.cost)
    best = ranked[0]
    zero_cost = abs(target)

    # 偏倚弃权（P1-3，2026-12-10）：处方已定，未知偏倚 b 会把真实给药点从
    # τ 挪到 τ + b；区间 [−b̂, +b̂] 内只要有一个 b 使真实时点落入禁光区 /
    # 无治疗窗 / 方向反转，这张处方就不安全，直接弃权。
    b_hat = bias_upper(night.phenotype, cfg)
    if b_hat > 0 and _bias_unstable(best, target, b_hat, cfg):
        return Plan(
            date=date,
            give_light=False,
            reason=(
                f"偏倚敏感性：处方在可行偏倚区间 [−{b_hat:.1f}, +{b_hat:.1f}] h "
                "内不稳定，弃权"
            ),
            target_shift=target,
            state=md.state,
            mode=mode,
            alternatives=_top(ranked, 3, night),
            rejected=rejected[:60],
        )

    # 「今日不给光」是一等状态，不是异常分支
    if zero_cost - best.cost < p.ambiguity_margin:
        return Plan(
            date=date,
            give_light=False,
            reason=f"今日不给光：最优候选仅比不给光好 {zero_cost - best.cost:.3f} h（< {p.ambiguity_margin}）",
            target_shift=target, state=md.state, mode=mode,
            alternatives=_top(ranked, 3, night), rejected=rejected[:60],
        )

    return Plan(
        date=date,
        give_light=True,
        reason=f"{why}；候选按代价排序取最优（实际目标 {target:+.2f} h，{mode} 模式）",
        midpoint=best.midpoint,
        start=best.start,
        end=best.end,
        tau=best.tau,
        dose=round(best.dose, 3),
        duration_min=best.duration_min,
        illuminance_kedi=round(best.dose / (best.duration_min / 60.0), 2),
        predicted_shift=round(best.shift, 3),
        target_shift=round(target, 3),
        confidence=_confidence(night, best, cfg),
        state=md.state,
        mode=mode,
        constraints=_constraint_report(best, night, cfg),
        alternatives=_top(ranked[1:], 3, night),
        rejected=rejected[:60],
    )


def _bias_unstable(best: Candidate, target: float, b_hat: float, cfg: AppConfig) -> bool:
    """处方在可行偏倚区间 [−b̂, +b̂] 内是否落入任一弃权边界。

    b 的符号约定：b = 真实 τ − 处方 τ，即未知偏倚叠加在处方时点上；
    扫描区间对称，符号约定不影响结论。步长 0.25 h，含两端。

    为什么用「真实 τ = 处方 τ + b」而不是像 ``bias_sensitivity`` 那样按
    ``cbtmin_override`` 重解：重解回答「如果知道偏倚会怎么开处方」，
    这里回答「这张处方在未知偏倚下安不安全」。弃权判据要的是后者——
    处方已经定了，未知偏倚只会平移真实给药点；平移后落入硬约束区，
    说明这份处方依赖偏倚恰好为 0，不可发。
    """
    n_steps = int(round(2.0 * b_hat / 0.25))
    for i in range(n_steps + 1):
        b = -b_hat + i * 0.25
        tau_true = (best.tau + b) % 24.0
        if circular_distance(tau_true, 0.0) < cfg.planner.safety_zone:
            return True
        if cfg.planner.dead_zone[0] <= tau_true <= cfg.planner.dead_zone[1]:
            return True
        if (prc.max_shift(tau_true, cfg.prc) > 0) != (target > 0):
            return True
    return False


def _top(cands: Iterable[Candidate], n: int, night: NightContext) -> list[dict[str, Any]]:
    return [
        {
            "clock": night.clock_str(c.midpoint),
            "duration_min": c.duration_min,
            "tau": round(c.tau, 2),
            "dose": round(c.dose, 2),
            "shift": round(c.shift, 3),
            "cost": round(c.cost, 3),
        }
        for c in list(cands)[:n]
    ]


def _confidence(night: NightContext, best: Candidate, cfg: AppConfig) -> float:
    """置信度只回答「这份处方有多可信」，不回答「光有多强」。"""
    sigma = max(night.tau_sigma, cfg.confidence.sigma_floor)
    slope = abs(prc.sensitivity(best.tau, cfg.prc))
    return round(max(0.0, min(1.0, 1.0 - slope * sigma / cfg.planner.max_shift_per_day)), 3)


def _constraint_report(best: Candidate, night: NightContext, cfg: AppConfig) -> list[str]:
    p = cfg.planner
    direction = "前移段" if best.shift < 0 else "后移段"
    return [
        f"τ = {best.tau:.2f} h（距 CBTmin），位于{direction}",
        f"|Δφ̂| = {abs(best.shift):.2f} h ≤ 单日上限 {p.max_shift_per_day:.2f} h",
        f"脉冲结束距就寝 {best.l_sleep:.1f} h ≥ {p.delay_to_bedtime:.1f} h",
        f"锚点不确定度 σ_tau = {night.tau_sigma:.3f} h",
        f"剂量 {best.dose:.2f} kEDI·h ≤ 可执行上限 {p.max_executable_dose:.1f} kEDI·h",
    ]


# --------------------------------------------------------------------------- #
# 偏倚稳健性
# --------------------------------------------------------------------------- #
def bias_sensitivity(
    night: NightContext,
    cfg: AppConfig = DEFAULT_CONFIG,
    grid: tuple[float, ...] = (-3.0, -2.0, -1.5, -1.0, -0.5, 0.0, 0.5, 1.0, 1.5, 2.0, 3.0),
) -> list[dict[str, Any]]:
    """扫「若真实相位比估计值早/晚 b 小时」。

    约定 ``bias = 估计值 − 真值``，故 ``cbtmin_true = cbtmin − bias``。
    输出用于 UI 的偏倚敏感性条：处方在 b 的可行区间内是否稳定。
    """
    out: list[dict[str, Any]] = []
    for b in grid:
        plan = build_plan(night, cfg, cbtmin_override=night.cbtmin - b)
        out.append(
            {
                "bias_h": b,
                "give_light": plan.give_light,
                "clock": night.clock_str(plan.midpoint) if plan.midpoint is not None else None,
                "shift": plan.predicted_shift,
                "mode": plan.mode,
            }
        )
    return out
