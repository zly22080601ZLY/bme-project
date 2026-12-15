"""决策层（一）：常态性门与降级。

对应中期汇报 3.3 节。核心纪律只有一句：
**清洗只允许「有效性门」删数据，且必须带物理原因码；「常态性门」只标记、不删除。**
这条纪律是为了让日落综合征——一个偏离常态的真实事件——不被当成伪迹删掉。

v2（ADR-0008）：有效性门与 ``Baseline`` 已迁至感知层（``sensing/validity.py``、
``sensing/baseline.py``）；本模块保留常态性门（只提示）与降级。为兼容旧 import，
这里仍重新导出 ``validity_gate``、``GateDecision``、``Baseline``。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import DEFAULT_CONFIG, AppConfig
from ..sensing.baseline import Baseline, _quantile  # noqa: F401
from ..sensing.validity import (  # noqa: F401
    REASON_CODES,
    GateDecision,
    ValidityResult,
    validity_gate,
)


@dataclass(frozen=True)
class AnomalyResult:
    flagged: bool
    is_event: bool
    channels_agreeing: int
    sustained_min: int
    recurring: bool
    caregiver_note: bool

    @property
    def verdict(self) -> str:
        if self.is_event:
            return "真实事件（计入事件档案，不进入基线统计）"
        if self.flagged:
            return "统计异常（标记，降权，不删除）"
        return "常态"


def normality_gate(
    *,
    deviation_z: float,
    channels_agreeing: int,
    sustained_min: int,
    recurring: bool = False,
    caregiver_note: bool = False,
) -> AnomalyResult:
    """常态性门：判断「偏不偏离常态」。**只标记，不删除**。

    真实事件的判据（汇报 3.3 节）：多通道一致 + 持续 ≥ 10 min + 跨天同钟点复现，
    或有照护者记录。伪迹通常只坏一个通道、秒级跳变、时间随机。

    v2：本门输出给照护者作提示（``NormalityHint``），由其在 纳入 / 降权 / 不纳入
    中三选一；不再写事件档案。接线状态：待试点多通道数据接入后启用，
    当前无调用方（如实标注，2026-12-10）。
    """
    flagged = abs(deviation_z) >= 2.0
    is_event = flagged and (
        (channels_agreeing >= 2 and sustained_min >= 10)
        and (recurring or caregiver_note)
    )
    return AnomalyResult(
        flagged=flagged,
        is_event=is_event,
        channels_agreeing=channels_agreeing,
        sustained_min=sustained_min,
        recurring=recurring,
        caregiver_note=caregiver_note,
    )


# --------------------------------------------------------------------------- #
# 降级
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Degradation:
    level: str
    note: str
    factor: float
    """展示用的折减系数：= 该档单日上限 / max_shift_per_day（1.0 / 0.5 / 0.0）。

    只由 ``cli.assemble`` 写进 payload 的 ``degradation`` 节供 UI 显示；
    ``planner.build_plan`` 不读取它，而是按 ``night.tau_sigma`` 与
    ``planner.bias_robust_width`` 独立判档。两处判据同源，但不存在
    「factor 被 planner 落实」的接线（2026-12-10 更正）。
    """


#: 安全模式（S6）的 σ_tau 阈值，h。与 decision/state_machine.next_state、
#: docs/40-safety/README.md 的表格一致。config.py 目前没有对应参数：按
#: AGENTS.md 铁律 4，未经明确同意不擅自往参数真相源加字段，故在此单点
#: 定义，避免 3.0 散落成多处字面量。
SAFE_SIGMA_H = 3.0


def degrade(
    *,
    missing_rate: float,
    tau_sigma: float,
    cfg: AppConfig = DEFAULT_CONFIG,
) -> Degradation:
    """按**相位不确定度**降级，而不是按缺失率降级（ADR-0004）。

    ``tau_sigma`` 由调用方按 σ_tau = √(b̂² + (σ_rand/√n)²) 算好后传入
    （``cli.assemble`` 用 ``validation.error_budget.tau_sigma``）。本函数不再
    拿 b̂ / σ_rand / n 重算一遍——旧实现两处计算，使传入的 ``tau_sigma``
    成为死参数（2026-12-10 修复：传 99.0 仍可能返回 normal）。
    调用方须先按 0.001 h 量化（``round(τ, 3)``）并把同一个值交给
    ``build_plan``，否则 (1.2, 1.2005) 区间两处档位会相反；note 用同精度显示。
    ``missing_rate`` 只进 note 文案，不触发降级。

    阈值与 ``planner.build_plan`` 同源同边界：

    | σ_tau | 降级 |
    |---|---|
    | ≥ SAFE_SIGMA_H（3.0 h）| safe（factor 0.0，冻结处方、保留监测）|
    | > bias_robust_width 且 < 3.0 h | reduced（维持档：上限压到 maintenance_cap）|
    | ≤ bias_robust_width | normal（factor 1.0）|

    ``bias_robust_width`` 读 ``cfg.planner``（默认 1.2 h）；恰等于 1.2 h
    不降档，与 planner 的 `>` 判据一致。旧「1.0–1.5 h 降权 ×0.7」档并入维持档。
    """
    width = cfg.planner.bias_robust_width
    cap = cfg.planner.max_shift_per_day
    maint = cfg.planner.maintenance_cap
    # 调用方按 0.001 h 量化后传入，note 用同精度，避免 1.2001 与 1.200 都显示
    # 「1.20 h」却一个判维持档、一个判正常运行。
    sigma_txt = f"{tau_sigma:.3f}"
    note_extra = f"，缺失率 {missing_rate:.0%}（仅记录，不触发降级）"
    if tau_sigma >= SAFE_SIGMA_H:
        return Degradation("safe", f"σ_tau = {sigma_txt} h，进入安全模式：冻结处方{note_extra}", 0.0)
    if tau_sigma > width:
        # cap = 0 是非法配置，但不要让它把降级路径炸成 ZeroDivisionError。
        factor = maint / cap if cap > 0 else 0.0
        return Degradation("reduced", f"σ_tau = {sigma_txt} h，维持档：上限压到 {maint:.2f} h{note_extra}", factor)
    return Degradation("normal", f"σ_tau = {sigma_txt} h，正常运行{note_extra}", 1.0)
