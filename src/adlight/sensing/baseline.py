"""个人基线（v2，从 ``decision/gates.py`` 迁入感知层）。

- 窗口长度 N(d) = min(14, 3 + d)，随天数增长
- 只用「有效（weight > 0）」样本估计；有效样本不足 5 个只出点估计、不画带
- **加权**中位数与加权四分位带：权重来自照护者确认
  ``BaselineChoice.weights``（1.0 纳入 / 0.5 降权 / 0.0 不纳入）；
  权重 0 的样本保留在 days/values 里，但不参与统计
- 等权时退化为原实现（线性插值分位数），保证与 v1 行为一致
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Baseline:
    """分段自适应基线（汇报 3.4 节）。

    - 窗口长度 N(d) = min(14, 3 + d)，随天数增长
    - 只在「常态日」上估计；常态日不足 5 个只出点估计、不画带
    - 用中位数与四分位距，不用均值 ± SD（单晚游走挪不动凌晨 2 点的中位数）
    """

    segment_id: int = 0
    days: list[float] = field(default_factory=list)
    values: list[float] = field(default_factory=list)
    weights: list[float] = field(default_factory=list)

    def _included(self) -> list[tuple[float, float]]:
        return [(v, w) for v, w in zip(self.values, self.weights) if w > 0]

    @property
    def window(self) -> int:
        return min(14, 3 + len(self._included()))

    def add(self, day: float, value: float, weight: float = 1.0) -> None:
        self.days.append(day)
        self.values.append(value)
        self.weights.append(max(0.0, float(weight)))

    def point(self) -> float | None:
        recent = self._included()[-self.window :]
        if not recent:
            return None
        return _weighted_quantile(recent, 0.5)

    def band(self) -> tuple[float, float] | None:
        """四分位带；有效样本不足 5 个返回 None（不画带）。"""
        recent = self._included()[-self.window :]
        if len(recent) < 5:
            return None
        iqr = _weighted_quantile(recent, 0.75) - _weighted_quantile(recent, 0.25)
        m = _weighted_quantile(recent, 0.5)
        return (m - iqr, m + iqr)

    def should_reset(self, new_value: float, change_point_sig: float, sd: float) -> bool:
        """变点检验触发重置；重置前冻结（汇报 3.7 节）。

        本函数只判两条：变点显著（sig ≥ 3.0）且新值偏离当前基线 ≥ 2 SD。
        「无激越/跌倒/新增用药」属调用方在改写基线前应做的临床排除，
        不在本函数判据内（2026-12-10 与实现对齐，删除旧「三条同时成立」表述）。
        """
        return change_point_sig >= 3.0 and abs(new_value - (self.point() or new_value)) >= 2 * sd


def _quantile(xs: list[float], q: float) -> float:
    if not xs:
        raise ValueError("empty")
    s = sorted(xs)
    pos = (len(s) - 1) * q
    lo = int(pos)
    hi = min(lo + 1, len(s) - 1)
    frac = pos - lo
    return s[lo] * (1 - frac) + s[hi] * frac


def _weighted_quantile(pairs: list[tuple[float, float]], q: float) -> float:
    """加权分位数；等权时退化为 :func:`_quantile`（保持与 v1 一致）。"""
    if not pairs:
        raise ValueError("empty")
    pairs = sorted(pairs)
    weights = [w for _, w in pairs]
    if all(abs(w - weights[0]) < 1e-12 for w in weights):
        return _quantile([v for v, _ in pairs], q)

    total = sum(weights)
    mids: list[float] = []
    acc = 0.0
    for _, w in pairs:
        mids.append((acc + w / 2.0) / total)
        acc += w
    if q <= mids[0]:
        return pairs[0][0]
    if q >= mids[-1]:
        return pairs[-1][0]
    for i in range(1, len(mids)):
        if q <= mids[i]:
            x0, x1 = mids[i - 1], mids[i]
            v0, v1 = pairs[i - 1][0], pairs[i][0]
            if x1 <= x0:
                return v1
            t = (q - x0) / (x1 - x0)
            return v0 + (v1 - v0) * t
    return pairs[-1][0]
