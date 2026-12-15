"""全局参数表 —— 唯一真相源（single source of truth）。

设计纪律（对应中期汇报 3.5 节末段）：**所有参数都必须带来源标注**，
因为它们是敏感性分析的对象，也是审稿人最先质疑的地方。

来源三类
--------
LIT  文献标定值，可引用，有明确出处
SET  本项目设定值，无外部标定，必须按 0.5x / 1x / 2x 做敏感性分析
CONS 安全/伦理约束，不参与优化，只做硬过滤

逐个参数的来源、推导与使用点见 ``docs/param-provenance.md``（审计表）；
改任何值都要在 PR 里写清 参数名 / 旧值 / 新值 / 来源。

时间坐标约定
------------
PRC 的自变量为 ``tau_star``：**相对 CBTmin 的小时数**。

    tau_star = t - CBTmin        （小时，取 (-12, +12]）

峰位直接取自 Khalsa 2003 原文（该文以 CBTmin 为相位 0）：前移峰 +4.05 h、
后移峰 +19.38 h（= CBTmin 前 4.62 h）。不再经由「相对睡眠中点 + 常数平移」
的换算链——原稿的 5.0/17.5 换算在 2026-12-10 对原文核对后废止
（后移峰差值达 3.18 h），详见 docs/90-adr/0002-tau-origin.md 与本模块
PRCParams 的字段注释。PRC 的物理原点本就是 CBTmin，把原点建在可测量的
生理量上，而不是建在行为量加一个常数换算上（见 docs/90-adr/0002-tau-origin.md）。
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(frozen=True)
class PRCParams:
    """相位反应曲线参数（double-Gaussian + 剂量饱和）。"""

    # --- 形态：文献峰位换到 CBTmin 坐标系（LIT, Khalsa 2003）---
    advance_peak: float = 4.05
    """前移峰位置，h after CBTmin（LIT, Khalsa 2003 原文：相位 4.05 h 处
    前移区基线到峰幅值 2.32 h）。

    旧值 3.7 由「相对睡眠中点 5.0 − 1.3」换算而来，与原文不符（差 0.35 h），
    2026-12-10 修订为原文值。"""
    delay_peak: float = 19.38
    """后移峰位置，h after CBTmin（LIT, Khalsa 2003 原文：相位 19.38 h
    = CBTmin 前 4.62 h 处后移区基线到峰幅值 2.70 h）。

    旧值 16.2 由「相对睡眠中点 17.5 − 1.3」换算而来，与原文差 3.18 h，
    2026-12-10 修订为原文值。"""
    sigma: float = 2.0
    """两个高斯峰的宽度（SET，无外部标定）。

    为什么取 2.0：它决定两个峰的重叠程度。取 2.0 时，前移峰（4.05）在 CBTmin
    处只剩 exp(−4.05²/8) ≈ 0.13 个峰高，后移峰（19.38）在同一处是
    exp(−19.38²/8) ≈ 4e-21 量级，
    所以"凌晨不给光"不必额外加约束就近似成立。要改它，得先拟合 Khalsa 2003
    原始 PRC 的半高宽——证据矩阵里没有这个数。
    """
    window_sigma: float = 1.0
    """CBTmin 邻域乘性窗宽度（SET；**定义性参数**）。

    窗函数 w(d) = 1 − exp(−d² / 2σw²)。取 σw = 1.0：到 CBTmin 距离 1 h 处
    相移能力被压到 w(1) ≈ 39%、2 h 处 w(2) ≈ 86%。
    （旧注释混用了 exp 与 1−exp 两种口径，2026-12-10 统一为 w 本身。）

    ⚠️ 它同时决定禁光半径：w(d) = 0.75 解出 d = √(2·ln4) = 1.665 h，
    `planner.safety_zone = 1.7` 就是这样来的。改这个值会**静默改变禁光区**，
    两处必须一起改。
    """

    # --- 幅值：Khalsa 实测峰值乘以折减系数（LIT）---
    measured_advance: float = 2.32
    """Khalsa 实测最大前移，h。"""
    measured_delay: float = 2.70
    """Khalsa 实测最大后移，h。"""
    advance_scale: float = 0.65
    """把实测峰值压到本项目剂量量级（SET，**可由 cap 与 d50 推出**）。

    推导：要求「半饱和剂量下的前移幅度 = 单日上限的 90%」。
        K(d50) = 1/(1+1) = 0.5（d50 = 1.0 kEDI·h）
        Aa     = 0.9 × max_shift_per_day / K(d50) = 0.45 / 0.5 = 0.90 h
        scale  = Aa / (measured_advance × ad_discount)
               = 0.90 / (2.32 × 0.6) = 0.6466 → 0.65（差 0.5%）
    """
    delay_scale: float = 0.44
    """把实测峰值压到本项目剂量量级（SET，两种读法都对不上到小数点）。

    读法一「0.7 × cap」：Ad = 0.35/0.5 = 0.70 h → 0.70/(2.70×0.6) = 0.4321。
    读法二「Ad = 0.8 × Aa」：0.8 × 2.32 × 0.65 / 2.70 = 0.4468。
    现值 0.44 落在这两个读数之间（差 1.8% / 1.6%）。2026-12-10 起明确记录：
    取两读法的中点作为设计选择，不偏向任一读法。两种读法都表达同一件事：
    **后移方向被刻意压低**（AD 患者优先前移、避免继续延迟）。
    """

    # --- AD 折减（LIT 方向, La Morgia 2016 / Herljevic 2005；SET 数值）---
    ad_discount: float = 0.6
    """晶状体密度增加 + 视网膜 mRGC 减少的复合折减（SET，区间 0.5–0.7 的中值）。

    为什么取中值：文献只支持**方向**——la Morgia 2016 的 mRGC 丢失、Herljevic 2005
    的老年褪黑素反应下降——没有任何一篇给出 0.6 这个合成折减系数。区间两端都无
    一手数据，居中不偏向任一侧；敏感性分析按 0.5/0.6/0.7 扫。
    """

    # --- 剂量饱和（LIT, Zeitzer 2000 形式；SET 取值）---
    d50: float = 1.0
    """半饱和剂量，kEDI·h（SET，**按短处方校准**，2026-12-03 由 3.0 下调）。

    校准锚点：一次短处方 2.5 klx × 30 min = 1.25 kEDI·h，要求它刚好走到单日上限。
        K(1.25) = 1.25/(1.25+1) = 0.556
        相移    = 0.556 × 形状峰值 0.9048 = 0.503 h ≈ max_shift_per_day 0.5 h  ✓

    为什么下调：旧值 3.0 隐含"标准处方 10 klx × 30 min = 5 kEDI·h"的假设。
    但执行层的典型处方是 30 min、2.5 klx 量级；在 d50=3.0 下同一处方只给
    0.27 h，永远够不到上限，剂量反应曲线整体右移。按短处方校准后，
    K 在 0–1.25 kEDI·h 内从 0 升到 0.56，正好覆盖实际可给的剂量段。

    已知副作用（需后续处理）：单日上限在 D = 1.24 kEDI·h 即被 reach
    （反解 D/(D+1) = 0.5/0.9048 = 0.5526 → D = 1.235），规划器不会
    输出超过该值的剂量。旧声明值 `max_executable_dose = 15` 远超这个
    反解上界，本次已随 A1 收到 1.5，与 d50 匹配，见 docs/param-provenance.md F8。

    来源：SET（取值）；LIT（形式与量级，Zeitzer 2000）。Zeitzer 2000 的
    ~106 lx 是褪黑素抑制 ED50；该文**同时给出相移剂量-响应的半饱和**
    119±43 lx（6.5 h 夜间暴露，按 0.6–0.9 mEDI/lx 折算约 0.5–0.7 kEDI·h），
    与本文 1.0 kEDI·h 同量级。但那是 6.5 h 后移区、年轻健康人；短脉冲/
    前移区的 d50 没有文献，故标 SET。旧注释断言「没有文献给相移的 d50」与
    文献事实相反，2026-12-10 修订。敏感性分析按 0.5/1/2 扫。
    """

    def amplitude(self, discount: float | None = None) -> tuple[float, float]:
        """返回 (前移幅值, 后移幅值)，单位 h。"""
        d = self.ad_discount if discount is None else discount
        return (
            self.measured_advance * self.advance_scale * d,
            self.measured_delay * self.delay_scale * d,
        )


@dataclass(frozen=True)
class AnchorParams:
    """相位锚点参数：行为族 + 温度族。"""

    # --- 误差量级（LIT）---
    sigma_behavioral: float = 1.45
    """行为锚单夜随机误差，h。取 Mayer 2025 体动预测 MAE 1.4 与
    DLMO-入睡 SD 1.52 的量级。"""
    sigma_thermal: float = 0.6
    """温度锚单夜随机误差，h（SET，待试点实测）。

    为什么先按 0.6 设：它必须显著小于行为锚的 1.45 h，否则"加温度通道能提高精度"
    这个立论不成立；取 1.45 的 41% 是给两路 DPG 差分的平滑效果留的定性余量。
    这是**假设**，不是实测——试点数据一到就应替换。
    """

    # --- 温度族：两个分支的先验滞后（SET；lag_peak / lag_fall 即 Δ1/Δ2）---
    # sigma_thermal 是夜-夜重复性，可由试点数据估；lag_* 需要 DLMO 真值。
    # 人群标定（n ≥ 5）只能消系统偏移（SE ≈ 1.0/√5 ≈ 0.45 h），个体 lag 仍偏 ±1.0 h；
    # 个体标定本期不可行（需每人一次 DLMO + 同夜皮温）——见 ADR-0006 第 3 条。
    lag_peak: float = 1.5
    """DPG 夜间峰 → CBTmin 的滞后，h。先验区间 0–3 h。

    取区间中点：在没有任何个体标定的情况下，中点是唯一不引入方向性偏见的选法。
    """
    lag_peak_sd: float = 1.0
    """先验 SD。区间 0–3 h 若视为均匀分布，SD = 3/√12 = 0.87 ≈ 1.0；取 1.0 略保守。"""

    lag_fall: float = 1.0
    """DPG 晨降沿 → CBTmin 的滞后，h。先验区间 0–2 h，取中点。"""
    lag_fall_sd: float = 0.75
    """先验 SD。均匀 0–2 h 的理论 SD = 0.58；取 0.75 是为"晨降沿比峰更难定位"留余量。"""

    # --- 门限 ---
    consistency_gap: float = 1.5
    """两分支差超过此值判不一致，h（SET，**可严格推出**）。

    推导：两分支各带 SD，差值的 SD = √(lag_peak_sd² + lag_fall_sd²) = √(1.0²+0.75²) = 1.25 h。
    取 1.2 倍该差值 SD 作判据（与分型用的离散度 SD 同口径）→ 1.2 × 1.25 = 1.50 h，与现值一致。
    """
    amplitude_gate: float = 0.8
    """DPG 峰谷差低于此值判效应器增益不足，°C（SET，无一手数据）。

    为什么是 0.8：取"健康老年人 DPG 夜峰谷差的一半"作经验判据，低于一半即认为
    血管舒缩增益塌缩。这个"一半"没有文献依据，Issue #7 也指出它和 iButton 的
    ±0.5 °C 精度存在表述冲突；正确做法是同晚双 iButton 实测重复性后再定。
    """
    distal_saturation: float = 25.0
    """远端温度低于此值时血管收缩饱和，动态范围塌缩，°C（CONS/SET，主线未使用）。

    25 °C 是外周血管已接近最大收缩、DPG 不再随核心温度变化的生理量级；
    主线已读取该值（thermal.diagnose / thermal_estimate 均使用）。
    """

    thermal_direction_gate: float = 0.4
    """方向检验门槛：夜间 DPG 均值 − 日间 DPG 均值 ≥ 0.4 °C（SET，
    ADR-0006 备注：前两版谐波相位/相关实现翻车后，按「夜间远端相对近端
    更暖」的生理事实定值，无一手数据）。

    2026-12-10 由 thermal.py 硬编码收编入 config（参数真相源纪律）。
    """

    morning_fall_drop: float = 0.5
    """晨降沿判定：连续三窗单调下降且累计降幅 > 0.5 °C（SET）。

    2026-12-10 由 thermal.py 硬编码收编入 config（参数真相源纪律）。
    """

    # --- 分支权重（SET）---
    branch_weight: float = 0.5
    """判不一致时主分支的降权系数（SET，对称假设，**非最优权重**）。

    取 0.5 的假设是「两分支同等可信，判不一致时各让一半」。
    严格逆方差权重应按 1/σ² 分配：1/1.0² : 1/0.75² = 1 : 1.78 → 0.36 / 0.64，
    并不对称。当前值属于保守的对称取法，若要改成逆方差需同时改两处逻辑。"""


@dataclass(frozen=True)
class PlannerParams:
    """给光点反解参数（对应汇报 3.5 节末段）。"""

    grid_step_min: int = 15
    """候选脉冲中点的枚举步长（SET，纯约定）。

    15 min 与临床排班/照护者操作的分辨率一致；它同时是所有时长的公约数
    （见 durations_min），因此其它时间参数都应是它的整数倍。
    """
    durations_min: tuple[int, ...] = (30, 45, 60, 90)
    """枚举时长档（SET，可由 grid_step_min 推出）。

    四个取值分别是 15 min 的 2/3/4/6 倍——枚举只走整数个步长。
    上限 90 min 受单次剂量与老年人依从性约束；下限 30 min 低于此则剂量不足以
    越过 d50 对应的有效区（见 d50 条目）。"""

    # --- 硬约束（CONS）---
    safety_zone: float = 1.7
    """|tau_star| 小于此值不出处方，h（SET，**可严格推出**）。

    推导：取窗口函数降到 75% 的距离作禁光半径
        w(d) = 1 − exp(−d²/2σw²) = 0.75，σw = window_sigma = 1.0
        d = √(2·ln 4) = 1.6651 → 取整 1.7
    所以真正的自由度是 window_sigma，这个值只能随它动。
    """
    dead_zone: tuple[float, float] = (6.7, 12.7)
    """无治疗窗，h after CBTmin（SET，**换算值**）。

    生理学判断「白天不给光」，直接以 CBTmin 为原点：以 CBTmin 03:30 计，
    窗口是钟点 10:12–16:12。旧注释称由「tau ∈ [8, 14] 平移 −1.3」得到；
    该换算链已随 PRC 峰位修订废止（2026-12-10），本窗口作为 SET 设定保留原值。
    注意：Khalsa 2003 原文未观察到显著无治疗窗（dead zone），本窗口是
    保守设定而非文献值，与原文的差异已在 docs/10-literature 引用说明中记录。
    """
    delay_to_bedtime: float = 3.0
    """后移段候选的脉冲结束时刻距就寝至少 3 h（SET，**无可靠引用**）。

    为什么取 3 h：后移脉冲若离就寝太近，光照的警觉效应与延迟效应会与入睡竞争，
    所以要求脉冲结束后至少留出一个完整"安静期"。3 h 是保守取值。
    说明：此前注释挂 Brown 2022，核查后该文献只覆盖照度共识、不含此条，
    引用已撤（param-provenance.md F4）。要标 LIT 必须另找源。
    """
    sleep_padding: float = 0.5
    """候选脉冲与睡眠段的最小间隔，h（SET，**可严格推出**）。

    = 2 × grid_step_min = 2 × 0.25 h。两个枚举步长的缓冲，保证脉冲不会被
    四舍五入贴到睡眠边界上。
    """
    max_shift_per_day: float = 0.5
    """单日相移硬上限，h（SET，临床保守取值，**不挂文献**）。

    生物钟再授时的经验范围是每天 0.5–1 h；取保守端 0.5 h，因为 AD 患者的
    依从性与相位估计误差都不支持按上限推进。注意它是**一族参数的基准**：
    maintenance_cap = cap/2、ambiguity_margin = cap/10、mu 与它量纲耦合（见下）。
    """
    maintenance_cap: float = 0.25
    """维持模式下的单日上限，h（SET，**可严格推出**）。

    = max_shift_per_day / 2。维持模式下只做一半，保证"不确定性高时不推激进方案"。
    """
    max_executable_dose: float = 1.5
    """单次脉冲可执行剂量上限，kEDI·h（SET，**由 d50 与单日上限反推**）。

    推导：让「满剂量」刚好略高于单日上限所需
        K(1.5) = 1.5 / (1.5 + 1.0) = 0.60
        最大可给相移 = 0.60 × 形状峰值 0.9048 = 0.543 h
        ≥ max_shift_per_day = 0.5 h，余量 8.6%
    即上限设成"够用即止"，而不是声明一个规划器永远用不到的数。

    历史：旧值 15.0（60 min × 15 kEDI 照度的量级）。在 d50=3.0 下该值已有
    大半区间是死区；d50 按短处方校准降到 1.0 后，单日上限在 D = 1.24 kEDI·h
    即被 reach（推导见 d50 条目），15 的声明值远超该上界。本次连同 A1 把
    上限收到与 d50 匹配的位置。
    """

    # --- 代价函数权重（SET，须做敏感性分析）---
    lam: float = 0.01
    """剂量罚项，1/(kEDI·h)（SET，量纲标定）。

    标定判据（2026-12-10 修正口径）：满剂量 1.5 kEDI·h × 0.01 = 0.015 h
    = 3% × 0.5 h。旧判据引用已随 A1 废弃的上限 15 kEDI·h（30%）；现值下
    罚项在候选间（剂量差 ≤ 1.5 kEDI·h）最多 0.015 h，仍弱于
    ambiguity_margin 0.05 h，不会主导排序，故保留 0.01。
    取 0.1 时罚项会主导排序，见 docs/30-validation/bias-vs-noise.md 的量纲讨论。
    """
    mu: float = 0.2
    """睡眠间隔罚项，1/h（SET，**可严格推出**）。

    推导：要求"脉冲结束距就寝少 15 min"恰好等值于一个弃权边际。
        mu × 0.25 h = ambiguity_margin = 0.05 h  →  mu = 0.2
    """
    ambiguity_margin: float = 0.05
    """非零最优与 D=0 的代价差小于此值则输出「今日不给光」（SET，**可严格推出**）。

    = max_shift_per_day / 10 = 0.5/10。取上限的十分之一作"值得动手"的最小差别，
    与相位估计的分辨能力（分钟级）相比仍宽，不会把噪声当收益。
    """

    # --- 偏倚稳健性（SET；本版新增，见 ADR-0003）---
    bias_robust_width: float = 1.2
    """可行偏倚区间宽度上限，h。超过则只做维持、不出纠正处方（SET，**可严格推出**）。

    = 1.2 × confidence.bias_upper_by_phenotype["stable"]（1.0）。
    1.2 倍与 consistency_gap 的 1.2×SD 判据同口径；含义：σ_tau 落入
    「稳定型 b̂ + 0.2 h 随机项余量」内才敢做纠正。稳定型约 5 夜后
    （σ=1.45/√5≈0.65，σ_tau≈1.19 ≤ 1.2）可进纠正档；其余分型 b̂ ≥ 1.5
    恒落维持档。旧值 1.0 与 σ_tau ≥ b̂ ≥ 1.0 互锁，导致纠正档对全部
    分型不可达（2026-12-10 修复，见 ADR-0003）。"""

    # --- v2 三参照与模式判定（SET；2026-12-15 经用户确认）---
    w_fluct: float = 0.15
    """今日波动的权重（d1 = φ − B_s）。SET：今日波动多半是噪声，不追。"""
    w_drift: float = 0.30
    """短期漂移的权重（d2 = B_s − B_l）。SET。"""
    w_target: float = 0.55
    """长期差距的权重（d3 = B_l − T）。SET；三者之和 = 1。"""
    observe_min_nights: int = 7
    """基线建立所需的最少有效夜数；不足则 S0 观察（不出方案）。SET。"""
    drift_threshold_se: float = 1.0
    """|d2| 超过该值（单位：SE）判短期漂移 → 维持档（S2）。SET。"""


@dataclass(frozen=True)
class SafetyParams:
    """安全约束与限幅（对应 3.9 节）。

    单日相移上限**不在这里重复定义**——唯一来源是
    ``PlannerParams.max_shift_per_day``（2026-12-03 删除本类的同名字段，
    见 docs/param-provenance.md F2）。
    """

    no_data_stop_days: int = 3
    """连续无有效夜数达到此值即转安全模式（SET，临床保守取值）。

    为什么是 3：一夜缺失可能只是脱戴，两夜可能只是设备问题，三夜仍无有效数据
    就无法排除真实恶化；取 3 是与 S0 自检流程一致的保守阈值，无直接文献。
    """
    icnirp_note: str = (
        "光生物安全依赖灯具 IEC 62471 认证；本系统不实现 ICNIRP 2013 "
        "逐波长加权计算（已知缺口 4），此字段仅作提醒，不构成数值安全上限。"
    )
    night_illuminance_cap: float = 10.0
    """夜间照明上限，lx melanopic EDI（LIT, Brown 2022 睡前 3 h 档 ≤ 10 lx；
    睡眠档 ≤ 1 lx 更严）。

    用于夜间安抚光取睡前档而非睡眠档，是设计取舍，2026-12-10 起明确记录
    （此前未写明）。注意单位是 lx（EDI），不是 kEDI。"""


@dataclass(frozen=True)
class ConfidenceParams:
    """置信度与降级参数。"""

    bias_upper_by_phenotype: dict[str, float] = field(
        default_factory=lambda: {
            "stable": 1.0,
            "delayed": 1.5,
            "advanced": 1.5,
            "fragmented": 3.0,
            "mixed": 3.0,
            "low_amplitude": 2.0,
        }
    )
    """各分型的偏倚上界 b̂，h（SET，**无可复核的分析产物**）。

    取值梯度按"该分型的相位可信度"排：稳定 1.0 < 延迟/提前 1.5 < 低振幅 2.0
    < 碎片化/合并 3.0。方向可辩护（越碎越不可信），但具体数值没有一手依据：
    此前注释所称"5 万人日级误差分析"在仓库里不存在，已改为如实标注（F5）。
    """
    sigma_floor: float = 0.3
    """σ 的数值下限，h（SET，**可严格推出**）。

    = sigma_thermal / √4 = 0.6 / 2。即"4 夜温度估计的标准误"，
    作为任何情况下都不可能低过的精度底：再低的 σ 视为模型自大，直接置底。
    """


@dataclass(frozen=True)
class TargetParams:
    """目标基线：老年常态节律下「应该落在几点」的 CBTmin 参照。

    用途
    ----
    决策层需要「目标相位」才能算出相位差：``offset = 估计 CBTmin − 目标基线``，
    再由 ``planner.target_shift`` 取反得到目标相移（正 = 延迟，负 = 前移）。

    基线怎么定
    ----------
    老年健康人群相对青年 CBTmin 前移约 1–1.5 h，在典型作息 22:30–06:30 下
    CBTmin 落在 03:00–04:00。先按 03:30 作常态，再按患者**固有倾向**平移
    0.75 h：自然偏早 → 02:45，自然偏晚 → 04:15。

    「固有倾向」指干预前的作息/家属描述/既往史里的大致判断，**不是**当前相位
    相对基线的偏差——后者正是要算的 offset。

    来源与限制
    ----------
    逐个值的来源见各字段 docstring，汇总表在
    ``docs/20-layers/decision/README.md``「目标基线的来源」一节。三条纪律：

    1. **哪部分是 LIT、哪部分是 SET 必须分开写**。「老年相对青年前移 1–1.5 h」
       有文献支持；「常态落在 03:30」是本研究对典型作息的假设，不是文献直接值。
    2. 绝对钟点随作息与实验方案漂移（Duffy 1998 的受控方案给出的是另一个钟点），
       所以基线锚在明确的作息假设上，可随假设整体平移。
    3. 三档与容忍带全部进敏感性分析（基线 ±0.75 h、容忍带 0.25/0.5/1.0 h），
       报告里只能写「参照假设」，不能写成「老年人的正常值」。
    """

    cbtmin_clock_typical: float = 3.5
    """常态目标 CBTmin，钟点 h（03:30）。

    SET（含 LIT 成分）。推导：假设老年典型作息 22:30 就寝 / 06:30 起床，
    CBTmin 落在起床前约 3 h → 03:30。
    LIT 成分：老年相对青年 CBTmin/DLMO 前移约 1–1.5 h（Cain 2010、Kim 2014；
    Czeisler 1992、Campbell & Dawson 1992 更早报告同一方向；Cain 2010 实为
    性别差异研究，引用错配，2026-12-10 记录，后续换 Duffy 1998/2002）。
    注意本基线（醒前 3 h）与行为锚换算（醒前 2 h，Khalsa 2003）来源不同、
    相差约 1 h：这是两套独立估计的未标定平移，由偏倚敏感性覆盖，
    2026-12-10 起在决策层文档同步说明。
    未采用 LIT 直接值的原因：文献绝对钟点随受控作息而异（Duffy 1998），
    与居家场景不可直接比，故锚在作息假设上。
    """
    cbtmin_clock_early: float = 2.75
    """自然偏早型目标 CBTmin，钟点 h（02:45）。

    SET。= 常态 03:30 − 0.75 h。0.75 h 取老年个体间 CBTmin SD 量级（≈1.0 h，
    与本项目 ``anchor.lag_peak_sd`` 同类假设）的 3/4 个 SD，作为「偏早一档」；
    没有文献规定「偏早型」该偏多少，这是设计选择。
    """
    cbtmin_clock_late: float = 4.25
    """自然偏晚型目标 CBTmin，钟点 h（04:15）。

    SET。= 常态 03:30 + 0.75 h，与偏早档对称；理由同 ``cbtmin_clock_early``。
    """
    tendency_tolerance: float = 0.5
    """判偏早/偏晚的门槛：与常态基线相差超过此值才改档，h（SET，可由内部参数推出）。

    取约 1 个估计标准误：行为锚单夜 σ = 1.45 h（``anchor.sigma_behavioral``），
    7 夜后 ≈ 1.45/√7 ≈ 0.55 h。低于门槛的分歧判为常态，避免把测量噪声
    当成生理倾向。
    """


@dataclass(frozen=True)
class EKFParams:
    """门控 EKF 的噪声与先验参数（SET，无外部标定）。

    2026-12-10 由 ekf.py 硬编码收编入 config（参数真相源纪律，
    docs/40-safety）。噪声参数决定后验区间宽度，是 B3 覆盖率的上游输入，
    必须可被敏感性分析点名；此前它们散落在 GatedEKF 的类默认值里。
    """

    q_theta: float = 0.01
    """acrophase 漂移过程噪声，小时/√h（SET）。"""
    q_amp: float = 1e-5
    """振幅过程噪声，默认极小（基线先验固定 A，SET）。"""
    q_base: float = 1e-5
    """基线过程噪声，默认极小（基线先验固定 B，SET）。"""
    r_obs: float = 0.05
    """观测噪声方差（SET）。"""
    p0_theta: float = 0.25
    """相位初始方差（SET；单通道观测无法同时辨识 θ/A/B，θ 放得较大）。"""
    p0_amp: float = 1e-6
    """振幅初始方差（SET，见 p0_theta 说明）。"""
    p0_base: float = 1e-6
    """基线初始方差（SET，见 p0_theta 说明）。"""


@dataclass(frozen=True)
class AppConfig:
    prc: PRCParams = field(default_factory=PRCParams)
    anchor: AnchorParams = field(default_factory=AnchorParams)
    planner: PlannerParams = field(default_factory=PlannerParams)
    target: TargetParams = field(default_factory=TargetParams)
    safety: SafetyParams = field(default_factory=SafetyParams)
    confidence: ConfidenceParams = field(default_factory=ConfidenceParams)
    ekf: EKFParams = field(default_factory=EKFParams)

    def to_dict(self) -> dict[str, Any]:
        """给 UI 与 JSON 输出用的可序列化视图。"""
        return asdict(self)


DEFAULT_CONFIG = AppConfig()


def bias_upper(phenotype: str, cfg: AppConfig = DEFAULT_CONFIG) -> float:
    """取该分型的偏倚上界；未知分型按最保守值处理。"""
    table = cfg.confidence.bias_upper_by_phenotype
    return table.get(phenotype, max(table.values()))


TARGET_TENDENCIES = ("early", "typical", "late")
"""固有节律倾向的取值：自然偏早 / 常态 / 自然偏晚。"""


def target_cbtmin_clock(tendency: str = "typical", cfg: AppConfig = DEFAULT_CONFIG) -> float:
    """按固有倾向取目标基线 CBTmin 钟点（h, mod 24）。

    未知取值一律按常态处理：宁可给群体参照，也不擅自判成偏早或偏晚。
    """
    t = cfg.target
    return {
        "early": t.cbtmin_clock_early,
        "late": t.cbtmin_clock_late,
    }.get(tendency, t.cbtmin_clock_typical)
