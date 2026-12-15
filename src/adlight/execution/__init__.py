"""执行层：把处方译为光参数，并通过安全门控。

对应中期汇报 3.7 节。优先级 **安全 > 睡眠 > 光疗**。
"""

from .light import (
    SPECTRUMS,
    LightCommand,
    NightDecision,
    NightInput,
    RunResult,
    execute,
    night_gate,
    to_command,
)

__all__ = [
    "LightCommand",
    "SPECTRUMS",
    "NightInput",
    "NightDecision",
    "RunResult",
    "execute",
    "night_gate",
    "to_command",
]
