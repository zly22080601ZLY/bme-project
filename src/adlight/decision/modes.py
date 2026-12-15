"""v2 四状态判定（替代旧 ``state_machine`` 的 S0–S7）。

判定接在 decision 层入口：组装参照之后、三参照加权之前。
优先级：``S3 冻结 > S0 观察 > S2 维持 > S1 正常``。

| 状态 | 名称 | 触发 | 动作 | cap |
|---|---|---|---|---|
| S0 | 观察 | 无有效夜，或 ``baseline_n < 7`` | 不出方案，只记录 | — |
| S1 | 正常 | 其余 | 出方案（可纠正） | 0.5 |
| S2 | 维持 | ``σ_tau > 1.2`` 或 ``|d2| > 1 SE`` | 出维持方案 | 0.25 |
| S3 | 冻结 | ``σ_tau ≥ 3`` 或 ``quality == D``（或临床联锁） | 不出方案，转人工 | — |

弃权**不是**状态（它是 cost 比较后的结果）。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..config import DEFAULT_CONFIG, AppConfig
from .gates import SAFE_SIGMA_H


@dataclass(frozen=True)
class ModeDecision:
    state: str
    name: str
    cap: float | None
    note: str


def classify_state(
    *,
    baseline_n: int,
    tau_sigma: float,
    quality_grade: str | None = None,
    drift_se: float | None = None,
    clinical_interlock: bool = False,
    degradation: str = "normal",
    cfg: AppConfig = DEFAULT_CONFIG,
) -> ModeDecision:
    """四状态判定（S0 观察 / S1 正常 / S2 维持 / S3 冻结）。"""
    p = cfg.planner
    if clinical_interlock:
        return ModeDecision("S3", "冻结", None, "临床联锁：停光并转人工随访")
    if baseline_n < p.observe_min_nights:
        return ModeDecision(
            "S0", "观察", None,
            f"基线建立中：有效夜 {baseline_n} < {p.observe_min_nights}，暂不出方案",
        )
    if degradation == "safe" or tau_sigma >= SAFE_SIGMA_H or quality_grade == "D":
        return ModeDecision("S3", "冻结", None, "冻结处方、保留监测")
    drift = drift_se is not None and abs(drift_se) > p.drift_threshold_se
    if tau_sigma > p.bias_robust_width or drift:
        why = f"σ_tau {tau_sigma:.2f} h" if tau_sigma > p.bias_robust_width else f"|d2| {abs(drift_se or 0):.2f} > {p.drift_threshold_se} SE"
        return ModeDecision("S2", "维持", p.maintenance_cap, f"维持档（{why}）：只做维持")
    return ModeDecision("S1", "正常", p.max_shift_per_day, "正常：可纠正")


def three_reference_shift(
    d1: float,
    d2: float,
    d3: float,
    *,
    cfg: AppConfig = DEFAULT_CONFIG,
) -> float:
    """三参照加权：Δ = clamp( −(w1·d1 + w2·d2 + w3·d3), ±max_shift_per_day )。

    d1 = φ − B_s（今日波动）、d2 = B_s − B_l（短期漂移）、d3 = B_l − T（长期差距）；
    d1 + d2 + d3 = φ − T。
    """
    p = cfg.planner
    raw = -(p.w_fluct * d1 + p.w_drift * d2 + p.w_target * d3)
    cap = p.max_shift_per_day
    return max(-cap, min(cap, raw))
