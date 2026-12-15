"""感知层：只取可用观测、不作临床判断。

对应中期汇报 3.2 节与表 2。包含：

- :mod:`adlight.sensing.io`       设备派生量的读入与时间对齐
- :mod:`adlight.sensing.quality`  质量分级与观测权重
- :mod:`adlight.sensing.phase`    cosinor 基线与门控 EKF 相位估计
- :mod:`adlight.sensing.anchors`  相位锚点（睡眠中点、活动起始点）与跨族融合
- :mod:`adlight.sensing.thermal`  双点皮温与 DPG（远端 − 近端）
- :mod:`adlight.sensing.readers`  公开数据集（RESILIENT）原始 CSV 读取
"""

from . import anchors, baseline, quality, thermal, validity  # noqa: F401
from .output import SensingOutput  # noqa: F401

__all__ = ["anchors", "baseline", "quality", "thermal", "validity", "SensingOutput"]

# 为什么包级只导入 anchors/quality/thermal：io 与 readers 依赖 pandas，
# 属可选依赖（AGENTS.md「核心算法只依赖标准库」）；包级导入它们会让
# 每次 import adlight.sensing 都拉起 pandas，破坏这条承诺。
