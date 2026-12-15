"""执行层（v2）：把处方译为光参数，并通过照护者确认门。

对应中期汇报 3.7 节。优先级 **安全 > 睡眠 > 光疗**。
"""

from .light import SPECTRUMS, ExecutionResult, LightCommand, execute, to_command

__all__ = ["ExecutionResult", "LightCommand", "SPECTRUMS", "execute", "to_command"]
