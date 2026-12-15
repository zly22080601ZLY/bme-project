"""决策层：清洗、基线、分型、处方生成。

对应中期汇报 3.3–3.6 节。两套 PRC 实现并存，用途不同：

- :mod:`adlight.decision.prc`        遗留工程占位模型（正弦两叶）+ S0–S9 状态机，
                                     已不服务于任何当前脚本，保留仅为历史对照
                                     （2026-12-10 审查后如实标注）
- :mod:`adlight.decision.prc_model`  双高斯叠加 + 剂量饱和的 PRC（Khalsa/Zeitzer），
                                     以 CBTmin 为原点，供给光点反解使用

给光点由 :mod:`adlight.decision.planner` 在 ``prc_model`` 上反解得到。
v2 的状态判定是 :mod:`adlight.decision.modes`（四状态：S0 观察 / S1 正常 / S2 维持 / S3 冻结）。
"""

from .prc import (
    MAX_DAILY_SHIFT_MIN,
    Decision,
    LightPrescription,
    PRCStateMachine,
    apply_safety_limits,
    expected_shift_minutes,
    light_window,
)
from . import prc_model
from .planner import NightContext, Plan, bias_sensitivity, build_plan, target_shift

__all__ = [
    "PRCStateMachine",
    "Decision",
    "LightPrescription",
    "expected_shift_minutes",
    "light_window",
    "apply_safety_limits",
    "MAX_DAILY_SHIFT_MIN",
    "prc_model",
    "NightContext",
    "Plan",
    "build_plan",
    "target_shift",
    "bias_sensitivity",
]
