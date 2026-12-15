"""adlight —— 面向 AD 患者昼夜节律的准闭环光疗决策工具箱。

包结构按 v2 的四层架构分区（ADR-0008）：

===== ==========================================================
层     模块
===== ==========================================================
感知   :mod:`adlight.sensing`  validity / baseline / io / quality / phase / anchors / thermal / readers
决策   :mod:`adlight.decision` prc（遗留占位） / prc_model（双高斯 PRC） /
                               planner（给光点反解） / modes（四状态判定） /
                               gates（常态性门与降级） / phenotyping
照护者 :mod:`adlight.caregiver` confirm（今日方案确认 / 基线纳入确认）
执行   :mod:`adlight.execution` light（光参数 + 照护者确认门）
===== ==========================================================

另有 :mod:`adlight.validation`（指标与误差预算）、:mod:`adlight.simulate`（仿真）、
:mod:`adlight.cli`（命令行）。

历史模块 ``adlight.io`` / ``adlight.quality`` / ``adlight.metrics`` / ``adlight.phase``
保留为兼容层，内部转发到新位置。
"""

__version__ = "0.2.0"

__all__ = ["__version__"]
