"""照护者确认层（v2，ADR-0008）：只做两次确认。

① 今日方案确认（`PlanConfirmation`）：执行 / 不执行（+ 自由文本原因）
② 基线纳入确认（`BaselineChoice`）：对每一路数据选 纳入(1.0) / 降权(0.5) / 不纳入(0.0)

另有 `NormalityHint`：决策层常态性门给出的“可能不合理”提示，给照护者看。
两者互相独立：不执行 ≠ 不入基线；不入基线 ≠ 不给光。
"""

from __future__ import annotations

from dataclasses import dataclass, field

STREAMS = ("sleep", "thermal", "activity")


def default_weights() -> dict[str, float]:
    return {s: 1.0 for s in STREAMS}


@dataclass(frozen=True)
class NormalityHint:
    """决策层常态性门的提示（给照护者看）；不删数据。"""

    date: str
    stream: str
    metric: str
    z: float
    suggestion: str = "include"  # include / downweight / exclude（只是建议）


@dataclass(frozen=True)
class PlanConfirmation:
    date: str
    accepted: bool
    reason: str | None = None  # 自由文本，不分类、不归因
    confirmed_at: str | None = None


@dataclass(frozen=True)
class BaselineChoice:
    date: str
    weights: dict[str, float] = field(default_factory=default_weights)

    def __post_init__(self) -> None:
        for stream, w in self.weights.items():
            try:
                v = float(w)
            except (TypeError, ValueError) as exc:  # pragma: no cover - 防御性
                raise ValueError(f"基线权重必须为数值：{stream}={w!r}") from exc
            if not (0.0 <= v <= 1.0):
                raise ValueError(f"基线权重必须在 [0, 1]：{stream}={w!r}")

    def weight_for(self, stream: str) -> float:
        return float(self.weights.get(stream, 1.0))
