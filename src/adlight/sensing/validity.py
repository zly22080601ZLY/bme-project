"""有效性门：判断数据「可不可信」。只有它能删数据。

v2（ADR-0008）：从 ``decision/gates.py`` 迁入感知层。

删的是**物理不可能**的数据：量程越界、设备故障、脱戴、伪迹。
**不删**“偏离个人常态”的数据——那属于决策层的常态性门，且只提示、不删除
（日落综合征是真实事件）。
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class GateDecision(str, Enum):
    """有效性门的三种出口。"""

    ACCEPT = "accept"
    DELETE = "delete"
    FLAG = "flag"


# 物理原因码：删数据必须能落到其中一条（汇报 3.3 节）
REASON_CODES = {
    "not_worn": "脱戴：接触丢失、方差塌陷且均值阶跃 > 1 °C",
    "fault": "故障：设备自检错误、时间戳回退",
    "impossible": "物理不可能值：心率越界、温度超出生理范围、负步数",
}


@dataclass(frozen=True)
class ValidityResult:
    decision: GateDecision
    reason_code: str | None = None
    note: str = ""


def validity_gate(
    *,
    missing_rate: float,
    artifact_rate: float,
    impossible_value: bool = False,
) -> ValidityResult:
    """有效性门：判断「可不可信」。只有它能删数据。

    接线状态：已接入 validation/realdata 的逐夜清洗（2026-12-10）。
    """
    if impossible_value:
        return ValidityResult(GateDecision.DELETE, "impossible", REASON_CODES["impossible"])
    if artifact_rate >= 0.5:
        return ValidityResult(GateDecision.DELETE, "fault", "伪迹率 ≥ 50%，整段不可用")
    if missing_rate >= 0.9:
        return ValidityResult(GateDecision.DELETE, "not_worn", "缺失 ≥ 90%，判为脱戴")
    if missing_rate >= 0.5:
        return ValidityResult(GateDecision.FLAG, None, "缺失 50%–90%，标记但不删")
    return ValidityResult(GateDecision.ACCEPT)
