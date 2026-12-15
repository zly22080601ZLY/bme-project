"""执行层（v2，ADR-0008）：处方 → 光参数 + 照护者确认门。

对应中期汇报 3.7 节。优先级 **安全 > 睡眠 > 光疗**。两步：

1. ``to_command``：把 decision 的 ``Plan`` 算出真正的光（``LightCommand``）
2. ``execute``：按照护者确认（``PlanConfirmation.accepted``）决定今天是否给光

旧 L2 当日适配、L3 实时门控、夜间门控与依从性条款已删除
（输入来源已随 UI 简化删除 / 设备未接入，见 ADR-0008）。
"""

from __future__ import annotations

from dataclasses import dataclass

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


def to_command(
    plan: Plan,
    start_clock: str,
    phase: str = "morning",
    cfg: AppConfig = DEFAULT_CONFIG,
) -> LightCommand | None:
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
class ExecutionResult:
    """v2 执行结果：executed / deferred / nothing。"""

    status: str
    command: LightCommand | None
    reason: str | None = None


def execute(
    plan: Plan,
    confirmation,
    *,
    start_clock: str,
    phase: str = "morning",
    cfg: AppConfig = DEFAULT_CONFIG,
) -> ExecutionResult:
    """两步执行（v2）：先算出真正的光，再按照护者确认决定今天是否给光。

    - ``plan.give_light=False`` → 不问照护者，直接 ``nothing``
    - ``accepted=False`` → ``deferred``（保留 command 作记录、不亮灯）
    - ``accepted=True`` → ``executed``
    """
    cmd = to_command(plan, start_clock=start_clock, phase=phase, cfg=cfg)
    if cmd is None:
        return ExecutionResult("nothing", None, plan.reason)
    if not confirmation.accepted:
        return ExecutionResult("deferred", cmd, confirmation.reason)
    return ExecutionResult("executed", cmd, None)
