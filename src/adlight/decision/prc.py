"""遗留工程占位：正弦两叶 PRC（历史对照，不服务当前任何脚本）。

v2 状态判定是 :mod:`adlight.decision.modes`（四状态：S0 观察 / S1 正常 /
S2 维持 / S3 冻结）；处方反解用 :mod:`adlight.decision.prc_model`（双高斯 PRC，
以 CBTmin 为原点）。本模块保留仅为历史对照，接口不再演进（2026-12-10 如实化）。
原 S0–S9 状态机（``PRCStateMachine``）已于 2026-12-15 删除。

方向约定
--------
本实现采用两叶 PRC 的常用约定：**Tmin 之后的光（生物早晨）产生相位提前，
Tmin 之前较远的光（傍晚）产生相位延迟**，即

    shift(Δt) = gain · sin(2π·Δt/24),   Δt = 给光起点 − Tmin

报告 2.3 节对方向的表述较简略，代码以本约定为准；PRC 与次日方案的文档入口
见 docs/index.md，细节见 docs/20-layers/decision/README.md。真实 PRC 应为
实测双叶曲线（当前用 prc_model.py），此处为工程占位模型。
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

TWO_PI = 2.0 * np.pi

#: 单日最大相位调整量（分钟）
MAX_DAILY_SHIFT_MIN = 30
#: 处方照度上限（lx），受 ICNIRP 曝辐限值约束的工程取值
MAX_LUX = 10_000
#: 单次照射时长上限（分钟）
MAX_DURATION_MIN = 120
# 本模块是遗留工程占位（见 README「两条实现线」），不读取 config.safety.*：
# 2026-12-10 删除本模块的 MAX_MISSING_DAYS / NIGHT_LUX_CAP 同名常量，
# 避免与参数真相源重复；这里不再声明任何「唯一来源」的接线。


@dataclass(frozen=True)
class LightPrescription:
    """一条可执行的光疗处方。"""

    start_hour: float
    duration_min: int
    lux: int
    cct_k: int
    direction: str  # "advance" | "delay" | "maintain"
    expected_shift_min: int
    note: str = ""


def expected_shift_minutes(
    start_hour: float,
    cbt_min_hour: float,
    gain_min: float = 90.0,
) -> float:
    """按两叶 PRC 估计给定给光时点的相移（分钟，正=提前）。"""
    dt = (start_hour - cbt_min_hour + 12.0) % 24.0 - 12.0
    return float(gain_min * np.sin(TWO_PI * dt / 24.0))


def light_window(
    direction: str,
    cbt_min_hour: float,
    advance_offset_h: float = 3.0,
    delay_offset_h: float = -9.0,
) -> float:
    """按方向给出给光窗口起点（小时）。

    提前：Tmin 之后 3 h（生物早晨）；延迟：Tmin 之前 9 h（傍晚）。
    """
    if direction == "advance":
        return (cbt_min_hour + advance_offset_h) % 24.0
    if direction == "delay":
        return (cbt_min_hour + delay_offset_h) % 24.0
    return (cbt_min_hour + 3.0) % 24.0


def apply_safety_limits(prescription: LightPrescription | None) -> tuple[LightPrescription | None, list[str]]:
    """把处方压到安全限幅内，并返回触发的限幅说明。"""
    if prescription is None:
        return None, []
    notes: list[str] = []
    lux = prescription.lux
    dur = prescription.duration_min
    if lux > MAX_LUX:
        lux = MAX_LUX
        notes.append(f"照度超过 {MAX_LUX} lx，已限幅")
    if dur > MAX_DURATION_MIN:
        dur = MAX_DURATION_MIN
        notes.append(f"时长超过 {MAX_DURATION_MIN} min，已限幅")
    if notes:
        prescription = LightPrescription(
            start_hour=prescription.start_hour,
            duration_min=dur,
            lux=lux,
            cct_k=prescription.cct_k,
            direction=prescription.direction,
            expected_shift_min=prescription.expected_shift_min,
            note="；".join(notes),
        )
    return prescription, notes
