"""感知层输出契约（v2，ADR-0008）。

一次交清：融合相位、不确定度、来源族、相对个人基线的偏移、个人基线、
有效性门质量与删除记录。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:  # 避免包级导入顺序问题
    from .quality import QualityReport


@dataclass(frozen=True)
class SensingOutput:
    cbtmin_clock: float
    sigma_h: float
    family: str
    offset_h: float | None = None
    baseline_median: float | None = None
    baseline_band: tuple[float, float] | None = None
    baseline_n: int = 0
    quality: "QualityReport | None" = None
    rejected: tuple[dict, ...] = ()
