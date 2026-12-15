"""执行层：处方 → 光参数、当日适配、分段实时门控与夜间门控。

对应中期汇报 3.7 节与 Issue #39。优先级 **安全 > 睡眠 > 光疗**。

三条硬规矩（写在代码里，不是注释里；破一条本层就变成第二个决策器）
------------------------------------------------------------------
R1 方向唯一：不得改变处方方向，只允许「延后 / 减量 / 取消」
R2 预算封顶：单日累计 ≤ 处方剂量 × 1.2；夜间光单独记账，不进治疗预算
R3 只降不升：照度、时长只能下调；上调必须回决策层重算

层内无状态：`DayBudget` 由调用方传入并回收，`to_segments()` 只读输入账本，
返回的新账本是新对象（见 `ExecutionResult.budget`）。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..config import DEFAULT_CONFIG, AppConfig
from ..decision.planner import Plan


@dataclass(frozen=True)
class LightCommand:
    """下发给灯具的可执行指令。"""

    start_clock: str
    duration_min: int
    illuminance_kedi: float
    spectrum: str
    ramp_seconds: int
    auto_off_min: int
    cooldown_min: int
    max_irradiance_note: str

    def describe(self) -> str:
        return (
            f"{self.start_clock} 起，{self.duration_min} min，"
            f"{self.illuminance_kedi:.1f} kEDI（{self.spectrum}），"
            f"{self.ramp_seconds}s 爬坡，{self.auto_off_min} min 自动熄灭"
        )


SPECTRUMS = {
    "morning": "晨间：短波富集，含 480 nm 峰（黄光滤除）",
    "evening": "傍晚：琥珀色，低短波成分",
    "night": "夜间：琥珀色，≤ 10 lx melanopic EDI",
}


def to_command(plan: Plan, start_clock: str, phase: str = "morning", cfg: AppConfig = DEFAULT_CONFIG) -> LightCommand | None:
    """把方案翻译成灯具指令。不给光时返回 None。"""
    if not plan.give_light or plan.illuminance_kedi is None or plan.duration_min is None:
        return None
    return LightCommand(
        start_clock=start_clock,
        duration_min=plan.duration_min,
        illuminance_kedi=plan.illuminance_kedi,
        spectrum=SPECTRUMS[phase if phase in SPECTRUMS else "morning"],
        ramp_seconds=60,
        auto_off_min=plan.duration_min + 5,
        cooldown_min=5,
        max_irradiance_note=cfg.safety.icnirp_note,
    )


@dataclass(frozen=True)
class RunResult:
    """v2 执行结果：executed / deferred / nothing。"""

    status: str
    command: "LightCommand | None"
    reason: str | None = None


def execute(
    plan: Plan,
    confirmation,
    *,
    start_clock: str,
    phase: str = "morning",
    cfg: AppConfig = DEFAULT_CONFIG,
) -> RunResult:
    """两步执行（v2）：先算出真正的光，再按照护者确认决定今天是否给光。

    - ``plan.give_light=False`` → 不问照护者，直接 ``nothing``
    - ``accepted=False`` → ``deferred``（保留 command 作记录、不亮灯）
    - ``accepted=True`` → ``executed``
    """
    cmd = to_command(plan, start_clock=start_clock, phase=phase, cfg=cfg)
    if cmd is None:
        return RunResult("nothing", None, plan.reason)
    if not confirmation.accepted:
        return RunResult("deferred", cmd, confirmation.reason)
    return RunResult("executed", cmd, None)


# --------------------------------------------------------------------------- #
# 原夜间门控（Issue #39 要求五个行为原样保留，不改）
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class NightInput:
    bed_motion: bool
    watch_motion: bool
    caregiver_confirm: bool
    off_bed: bool
    sitting_up: bool
    agitation: bool
    minutes_since_last_light: float = 999.0


@dataclass(frozen=True)
class NightDecision:
    light: bool
    illuminance: float
    reason: str


def night_gate(n: NightInput, cfg: AppConfig = DEFAULT_CONFIG) -> NightDecision:
    """三级确认：纯布尔 2-of-3 投票，无时间一致性校验。

    - 床垫 / 腕表 / 照护者确认三类通道任意两类为真 → 判为确认觉醒；
      NightInput 无时间戳，结构上不存在「±10 min 同向」校验
      （待事件时间戳接入后补）
    - 单设备通道或缺失 → 0 lx
    - 独居体现为 caregiver_confirm=False：仍须床垫 + 腕表两类设备通道
      同时确认，并非「独居即 0 lx」
    - 确认觉醒之外还须叠加"有安抚需求"（离床、坐起、激越）
    """
    confirmed = (n.bed_motion and n.watch_motion) or (n.bed_motion and n.caregiver_confirm) or (
        n.watch_motion and n.caregiver_confirm
    )
    if not confirmed:
        return NightDecision(False, 0.0, "确认不足：单设备通道或缺失 → 0 lx")
    needs_soothing = n.off_bed or n.sitting_up or n.agitation
    if not needs_soothing:
        return NightDecision(False, 0.0, "确认觉醒但无安抚需求（安静清醒不给光）")
    if n.minutes_since_last_light < 5:
        return NightDecision(False, 0.0, "冷却期内（5 min）")
    return NightDecision(
        True,
        cfg.safety.night_illuminance_cap,
        f"确认觉醒 + 安抚需求：≤ {cfg.safety.night_illuminance_cap:.0f} lx、琥珀色、"
        "60 s 爬坡、20 min 自动熄灭；不计入治疗剂量",
    )


def revoke_on_sleep_sign(sign: bool) -> str:
    """出现睡眠征象后在下一个可判读单元内撤销。"""
    return "撤销照明（下一可判读单元：分期按段、体动按 epoch）" if sign else "维持"


# --------------------------------------------------------------------------- #
# Issue #39：数据结构（P1）
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class DayContext:
    """当日，起床后确定；由调用方填，execution 不采集。"""

    actual_wake: float | None
    away_from_home: bool
    device_ready: bool
    fell_today: bool
    med_changed: bool
    caregiver_present: bool


@dataclass(frozen=True)
class LiveState:
    """实时，每段开始前刷新；字段是 NightInput 的超集。"""

    bed_motion: bool
    watch_motion: bool
    caregiver_confirm: bool
    off_bed: bool
    sitting_up: bool
    agitation: bool
    minutes_since_last_light: float = 999.0

    def to_night_input(self) -> NightInput:
        return NightInput(
            bed_motion=self.bed_motion,
            watch_motion=self.watch_motion,
            caregiver_confirm=self.caregiver_confirm,
            off_bed=self.off_bed,
            sitting_up=self.sitting_up,
            agitation=self.agitation,
            minutes_since_last_light=self.minutes_since_last_light,
        )


@dataclass
class DayBudget:
    """当日账本。必须由调用方持有；execution 只读输入、返回新副本。"""

    prescribed_kedi_h: float
    used_kedi_h: float = 0.0
    night_lx_min: float = 0.0
    segments_done: int = 0

    def can_afford(self, dose: float, cap_ratio: float = 1.2) -> bool:
        """R2：单日累计 ≤ 处方剂量 × cap_ratio。"""
        return self.used_kedi_h + dose <= self.prescribed_kedi_h * cap_ratio

    def copy(self) -> "DayBudget":
        return DayBudget(self.prescribed_kedi_h, self.used_kedi_h,
                         self.night_lx_min, self.segments_done)


@dataclass(frozen=True)
class PrescriptionWindow:
    """L1 交给 L2 的处方窗口：方向 / 时点 / 照度 / 时长 / 叶位。

    `tau_before` 是处方中点距 CBTmin 的小时数（`plan.tau`），用于跨叶检查。
    """

    start_clock: str
    duration_min: int
    illuminance_kedi: float
    tau_before: float
    spectrum: str = "morning"


def window_from_plan(plan: Plan, start_clock: str, spectrum: str = "morning") -> PrescriptionWindow:
    """从 `Plan` 构造处方窗口；不给光或缺字段时直接报错，不静默造窗口。"""
    if not plan.give_light or plan.duration_min is None or plan.illuminance_kedi is None:
        raise ValueError("Plan 不给光或缺时长/照度，不能构造处方窗口")
    return PrescriptionWindow(
        start_clock=start_clock,
        duration_min=plan.duration_min,
        illuminance_kedi=plan.illuminance_kedi,
        tau_before=plan.tau if plan.tau is not None else 0.0,
        spectrum=spectrum,
    )


@dataclass(frozen=True)
class LightSegment:
    start_clock: str
    end_clock: str
    illuminance_kedi: float
    spectrum: str
    reason: str


@dataclass(frozen=True)
class ExecutionResult:
    status: str  # executed / adjusted / deferred / refused
    segments: tuple[LightSegment, ...]
    reason_code: str
    budget: DayBudget


@dataclass(frozen=True)
class SegmentDecision:
    allow: bool
    illuminance_kedi: float
    night_lx: float
    reason: str
    is_night: bool


#: 四种 status 的原因码；每个 status 都必须带一个，否则事后无法归因。
#: BUDGET_EXCEEDED 属于 refused：R2（预算封顶）是模块级硬规矩，回退路径
#: （mode="planned"）也不得例外——预算不足时拒绝并转人工，而不是减量照发。
#: BUDGET_TRUNCATED 属于 adjusted：adaptive 已发部分段后预算耗尽、余段停发；
#: 一段都没发成则同样落 refused / BUDGET_EXCEEDED。
STATUS_REASON_CODES = {
    "executed": ("AS_PRESCRIBED", "NIGHT_SOOTHING"),
    "adjusted": ("LATE_WAKE_SHIFT", "GLARE_DOWNGRADE", "BUDGET_TRUNCATED"),
    "deferred": ("AWAY_FROM_HOME", "DEVICE_NOT_READY", "PLAN_NO_LIGHT",
                 "LIVE_GATE_BLOCKED", "NIGHT_GATE_BLOCKED"),
    "refused": ("FELL_TODAY", "PHOTOSENSITIVE_MED", "SHIFT_CROSSES_LOBE",
                "BUDGET_EXCEEDED"),
}


# --------------------------------------------------------------------------- #
# Issue #39：叶判定与实时门控（P3）
# --------------------------------------------------------------------------- #
def same_lobe(tau_before: float, tau_after: float, cfg: AppConfig = DEFAULT_CONFIG) -> bool:
    """R1：平移后必须仍在同一治疗叶内；跨过无治疗窗/禁光区即视为改方向。

    边界全部读 config.planner，不写字面量：前移叶 (safety_zone, dead_zone[0])，
    后移叶 (dead_zone[1], 24 − safety_zone)。
    """
    sz = cfg.planner.safety_zone
    d0, d1 = cfg.planner.dead_zone

    def lobe(t: float) -> int:
        t = t % 24.0
        if sz < t < d0:
            return -1  # 前移叶
        if d1 < t < 24.0 - sz:
            return +1  # 后移叶
        return 0  # 禁光区 / 无治疗窗

    return lobe(tau_before) == lobe(tau_after) != 0


def segment_gate(
    state: LiveState,
    *,
    mode: str = "adaptive",
    cfg: AppConfig = DEFAULT_CONFIG,
    budget: DayBudget | None = None,
    dose: float = 0.0,
    illuminance_kedi: float = 0.0,
    cap_ratio: float = 1.2,
) -> SegmentDecision:
    """实时门控：夜间走 `mode="night"`（复用原 night_gate），治疗段走 adaptive。

    治疗段四条判据：两路确认 + 清醒/安抚需求 + 冷却够 + 预算够。
    任一不满足 → 该段 0 lx，不产生新窗口。
    """
    if mode == "night":
        nd = night_gate(state.to_night_input(), cfg)
        return SegmentDecision(
            allow=nd.light,
            illuminance_kedi=0.0,
            night_lx=nd.illuminance if nd.light else 0.0,
            reason=nd.reason,
            is_night=True,
        )

    confirmed = (
        (state.bed_motion and state.watch_motion)
        or (state.bed_motion and state.caregiver_confirm)
        or (state.watch_motion and state.caregiver_confirm)
    )
    if not confirmed:
        return SegmentDecision(False, 0.0, 0.0, "两路确认缺一 → 0 lx", False)
    # 为什么照护者确认即满足「安抚需求」条件：照护者主动确认本身就说明
    # 有人在场照看，视为在场监督，可以开治疗光——设备通道只证明「醒着」，
    # 照护者确认证明「有人管」。因此 needs 里并上 caregiver_confirm。
    needs = state.off_bed or state.sitting_up or state.agitation or state.caregiver_confirm
    if not needs:
        return SegmentDecision(False, 0.0, 0.0, "无清醒/安抚需求 → 0 lx", False)
    if state.minutes_since_last_light < 5:
        return SegmentDecision(False, 0.0, 0.0, "冷却期内（5 min）→ 0 lx", False)
    if budget is not None and not budget.can_afford(dose, cap_ratio):
        return SegmentDecision(False, 0.0, 0.0, "当日预算不足 → 停", False)
    return SegmentDecision(True, illuminance_kedi, 0.0, "门控通过", False)


def _clock_add(clock: str, minutes: float) -> str:
    """钟点加分钟（mod 24h），用于窗口平移与分段起点。"""
    h, m = (int(x) for x in clock.split(":"))
    total = int(round(h * 60 + m + minutes)) % (24 * 60)
    return f"{total // 60:02d}:{total % 60:02d}"


# --------------------------------------------------------------------------- #
# Issue #39：当日适配 + 分段执行（P2 + P3）
# --------------------------------------------------------------------------- #
def to_segments(
    plan: Plan,
    day: DayContext,
    state: LiveState,
    budget: DayBudget,
    window: PrescriptionWindow,
    *,
    cfg: AppConfig = DEFAULT_CONFIG,
    mode: str = "adaptive",
    glare: bool | float = False,
    shift_min: float = 0.0,
    cap_ratio: float = 1.2,
) -> ExecutionResult:
    """在处方窗口内「打折扣」，不产生新窗口、不改方向。

    `mode="planned"` 是回退路径：原样翻译成单段（等价 `to_command`），
    但 R2 预算检查不豁免——超预算返回 `refused`/`BUDGET_EXCEEDED`。
    `mode="adaptive"` 依次走 可行性门 → 时点平移 → 剂量减档 → 分段 → 实时门控 → 记账。
    """
    out = budget.copy()

    if mode == "planned":
        cmd = to_command(plan, window.start_clock, window.spectrum, cfg)
        if cmd is None:
            return ExecutionResult("deferred", (), "PLAN_NO_LIGHT", out)
        # R2 预算检查必须先于记账：planned 是回退路径，但回退只换执行路径，
        # 不豁免预算封顶（模块级硬规矩，无例外）。超预算 → refused 转人工，
        # 而不是「减量照发」——减量决策只能由决策层重算，execution 不得代劳。
        dose_full = cmd.illuminance_kedi * cmd.duration_min / 60.0
        if not out.can_afford(dose_full, cap_ratio):
            return ExecutionResult("refused", (), "BUDGET_EXCEEDED", out)
        seg = LightSegment(
            cmd.start_clock, _clock_add(cmd.start_clock, cmd.duration_min),
            cmd.illuminance_kedi, cmd.spectrum, "按处方原样执行（planned 回退）",
        )
        out.used_kedi_h += cmd.illuminance_kedi * cmd.duration_min / 60.0
        out.segments_done += 1
        return ExecutionResult("executed", (seg,), "AS_PRESCRIBED", out)

    # 1 可行性门
    if day.fell_today:
        return ExecutionResult("refused", (), "FELL_TODAY", out)
    if day.med_changed:
        return ExecutionResult("refused", (), "PHOTOSENSITIVE_MED", out)
    if day.away_from_home:
        return ExecutionResult("deferred", (), "AWAY_FROM_HOME", out)
    if not day.device_ready:
        return ExecutionResult("deferred", (), "DEVICE_NOT_READY", out)
    if not plan.give_light:
        return ExecutionResult("deferred", (), "PLAN_NO_LIGHT", out)

    # 2 时点平移：≤ 30 min，且不得跨叶
    shift = max(-30.0, min(30.0, shift_min))
    if shift != 0.0 and not same_lobe(window.tau_before, window.tau_before + shift / 60.0, cfg):
        return ExecutionResult("refused", (), "SHIFT_CROSSES_LOBE", out)

    # 3 剂量减档：只降不升（R3）
    if isinstance(glare, bool):
        factor = 0.7 if glare else 1.0
    else:
        factor = max(0.0, min(1.0, float(glare)))
    illuminance = window.illuminance_kedi * factor
    duration = window.duration_min
    assert illuminance <= window.illuminance_kedi and duration <= window.duration_min

    # 4 分段：30–90 min 拆成 2–4 段，段间冷却 5 min
    n = max(2, min(4, round(duration / 30)))
    # 段长 =（处方时长 − (n−1)×冷却 5 min）/ n：冷却从段长里扣除，而不是
    # 在段外追加。保证「末段结束 = 起点 + 处方时长」，窗口不再被
    # (n−1)×5 min 的冷却延出——否则后移段会侵蚀决策层预留的
    # 「距就寝 ≥3 h」余量（planner.delay_to_bedtime），那是决策层算好的
    # 安全边界，执行层无权吃掉。代价是总给光时长随段数略减（≤ 处方，
    # 方向安全，符合 R3 只降不升）。处方最短 30 min（config durations_min），
    # (n−1)×5 ≤ 15 < 30，段长恒为正。
    # 剂量口径：`budget.used_kedi_h` 是实际下发剂量（按扣掉冷却的段长求和），
    # 比处方剂量少 (n−1)×5 min 的给光时长；决策层 `Plan.predicted_shift`
    # 仍按处方剂量估算。执行层不回写预测（R1/R3：那是决策层职责），引用
    # 相移预测时须标明「按处方剂量，非实测送达剂量」。
    seg_min = (duration - (n - 1) * 5.0) / n
    start = _clock_add(window.start_clock, shift)

    status, reason_code = "executed", "AS_PRESCRIBED"
    if shift != 0.0:
        status, reason_code = "adjusted", "LATE_WAKE_SHIFT"
    if factor < 1.0:
        status, reason_code = "adjusted", "GLARE_DOWNGRADE"

    segments: list[LightSegment] = []
    truncated = False
    for i in range(n):
        dose_seg = illuminance * seg_min / 60.0
        if not out.can_afford(dose_seg, cap_ratio):
            truncated = True
            break  # 预算封顶：后面各段全停，并如实标注截断原因
        dec = segment_gate(state, mode="adaptive", cfg=cfg, budget=out,
                           dose=dose_seg, illuminance_kedi=illuminance, cap_ratio=cap_ratio)
        if not dec.allow:
            continue  # 该段 0 lx
        seg_start = _clock_add(start, i * (seg_min + 5.0))
        segments.append(LightSegment(
            seg_start, _clock_add(seg_start, seg_min), illuminance, window.spectrum,
            f"处方窗口内第 {i + 1}/{n} 段；{dec.reason}",
        ))
        out.used_kedi_h += dose_seg
        out.segments_done += 1

    if truncated:
        # 截断比时点平移 / 眩光降档更该被看见：至少发了一段 → adjusted；
        # 一段都没发 → refused（与 planned 回退路径同一原因码）。
        status = "adjusted" if segments else "refused"
        reason_code = "BUDGET_TRUNCATED" if segments else "BUDGET_EXCEEDED"

    if not segments and status == "executed":
        status, reason_code = "deferred", "LIVE_GATE_BLOCKED"
    return ExecutionResult(status, tuple(segments), reason_code, out)


def night_segments(
    state: LiveState,
    budget: DayBudget,
    *,
    cfg: AppConfig = DEFAULT_CONFIG,
    start_clock: str = "02:00",
    duration_min: int = 20,
) -> ExecutionResult:
    """夜间安抚光：不进治疗预算，只累加 `night_lx_min`（R2）。"""
    out = budget.copy()
    dec = segment_gate(state, mode="night", cfg=cfg)
    if not dec.allow:
        return ExecutionResult("deferred", (), "NIGHT_GATE_BLOCKED", out)
    out.night_lx_min += dec.night_lx * duration_min
    seg = LightSegment(
        start_clock, _clock_add(start_clock, duration_min), 0.0,
        SPECTRUMS["night"], dec.reason,
    )
    return ExecutionResult("executed", (seg,), "NIGHT_SOOTHING", out)
