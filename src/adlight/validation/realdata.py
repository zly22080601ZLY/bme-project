"""真实数据（RESILIENT）上的睡眠结构、静息-活动振幅与分型特征。

为什么单独一个模块
------------------
B4 要求把 ``validation.indicators.stratify`` 在真实数据上跑一遍。真实数据只有
ScanWatch 的睡眠分期与步数，没有皮温、心率也稀疏，因此能在真实数据上算的
只有**行为族**的量：睡眠中点、睡眠效率、WASO、觉醒次数、小睡、活动振幅。
本模块把「从 Sleep_state / ScanWatch_Steps 到分型三维输入」这段换算集中在一处，
脚本与测试共用，避免再写一套解析逻辑（见 AGENTS.md「环境与运行」最后一节）。

口径与已知限制
--------------
- 时间戳原为 UTC，本模块统一按 **UTC 钟点**处理。队列在英国，夏令时期间
  当地钟点比 UTC 早 1 h；分层结果只依赖队列内相对位置，常数平移不影响，
  但报告里写绝对钟点时要注明是 UTC。
- 行为锚的换算 ``CBTmin = 睡眠中点 + (时长/2 − 2)`` 是**未标定的常数假设**
  （见 ``sensing.anchors.behavioral_estimate`` 的警告），真实数据上它只是
  「行为族 CBTmin 代理」，不是生理真值。
- 真实数据没有 DLMO / CBT 真值，所以「相对参照的误差」在本模块里定义为
  **逐夜相对本人多夜中位数的离散度**，不是精度；报告里必须按这个措辞写。
- 切夜口径与 ``sensing.readers.Participant.nights`` 完全一致：相邻睡眠段的
  **起始差** > 3600 s 才切块（详见 ``night_stats`` 为什么选 readers 口径）。
- 逐夜清洗接 ``decision.gates.validity_gate``：DELETE 夜不进入任何锚点统计，
  FLAG 夜进入但带 ``flagged`` 标记；各原因码计数经 ``night_stats`` 的
  ``diagnostics`` 出参累计，供 SubjectResult 诊断。normality_gate 本轮不接：
  真实数据缺多通道信号，无法判「多通道一致」，先只做有效性门。
- 小睡日均的分母是「含夜记录的天数」，不是日历日数（详见
  ``nap_minutes_per_day`` 为什么改口径）。
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import mean

import numpy as np
import pandas as pd

from ..sensing.validity import GateDecision, validity_gate
from ..decision.phenotyping import DirectionInput, FeatureInput, phenotype
from ..sensing.anchors import SleepNight, circular_median, sleep_midpoint

#: 主睡段最短时长（h），与 ``sensing.readers.Participant.nights`` 一致
MIN_MAIN_SLEEP_H = 2.0
#: 判定小睡的钟表窗（UTC 小时，左闭右开）
NAP_WINDOW = (7.0, 21.0)
#: 清醒段短于此值不计一次觉醒（min）
MIN_AWAKENING_MIN = 5.0
#: 行为锚换算：CBTmin = 醒来前 2 h（未标定常数，见模块 docstring）
WAKE_BEFORE_CBTMIN_H = 2.0


def _hours_between(start, end) -> float:
    return (end - start).total_seconds() / 3600.0


def _clock_hour(ts) -> float:
    return ts.hour + ts.minute / 60.0 + ts.second / 3600.0


@dataclass(frozen=True)
class NightStats:
    """一夜主睡段的派生量，附逐夜有效性门（validity_gate）的清洗结论。"""

    bed_clock: float
    wake_clock: float
    duration_h: float
    efficiency: float
    waso_min: float
    awakenings: int
    # --- 有效性门输入与结论（本轮新增；DELETE 夜不会出现在列表里）---
    missing_rate: float = 0.0
    """主睡段窗口内未被任何分期行覆盖的时间比例（口径见 night_stats）。"""
    artifact_rate: float = 0.0
    """睡眠分期表无方差通道，恒取 0（最诚实的近似，口径见 night_stats）。"""
    impossible_value: bool = False
    """窗口内存在 Start ≥ End 或 state_value 不在 0–3 的行。"""
    flagged: bool = False
    """FLAG 夜：进入锚点统计但带标记；DELETE 夜已剔除。"""
    gate_reason_code: str | None = None
    """DELETE 原因码（not_worn / fault / impossible）；FLAG / ACCEPT 为 None。"""
    gate_note: str = ""
    """validity_gate 的说明文案（FLAG 时写明「标记但不删」）。"""

    @property
    def midpoint(self) -> float:
        return (self.bed_clock + self.duration_h / 2.0) % 24.0

    @property
    def cbtmin_proxy(self) -> float:
        """行为族 CBTmin 代理：中点 +（时长/2 − 2）。"""
        return (self.midpoint + self.duration_h / 2.0 - WAKE_BEFORE_CBTMIN_H) % 24.0


def _bump(diagnostics: dict[str, int] | None, key: str) -> None:
    """诊断计数累加；diagnostics 为 None 时不收集（出参可选）。"""
    if diagnostics is not None:
        diagnostics[key] = diagnostics.get(key, 0) + 1


def night_stats(state_df, diagnostics: dict[str, int] | None = None) -> list[NightStats]:
    """从睡眠分期表提取主睡段，并做逐夜有效性门清洗（``validity_gate``）。

    切夜口径（与 ``sensing.readers.Participant.nights`` 统一）：相邻睡眠段的
    **起始差** > 3600 s 才切块。为什么选 readers 口径：readers 是数据入口，
    其余口径必须与其对齐；start-to-start 判据对「睡眠 → 短暂清醒 → 再入睡」
    天然容错。旧版用「本段起点 − 上一段终点」比较，在起始差 [60,61) min
    且中间夹着清醒段时，会与 readers 切出不同的块数（同一个人、两个
    入口、两套夜）。

    逐夜质量（口径与 ``sensing.quality`` 一致）：
    - missing_rate：主睡段窗口 [块起点, 块终点] 内未被任何分期行覆盖的
      时间比例。睡眠分期表没有 NaN 标记，「行缺口」就是缺失——与
      ``quality.missing_rate`` 的「缺失样本占比」同语义；
    - artifact_rate：睡眠分期是离散标签（0–3）、没有方差通道，
      ``quality.zero_variance_ratio`` 的「长恒值段」判据不适用（连续 light
      段是正常睡眠），取 0.0 并注明：这是「不因伪迹删夜」的最诚实近似，
      夜间伪迹主要由活动/温度通道暴露，睡眠垫分期自带设备侧清洗；
    - impossible_value：窗口内存在 Start ≥ End 或 state_value 不在 0–3
      （含 NaN）的行，即物理不可能。

    清洗（``decision.gates.validity_gate``）：DELETE 夜不进入返回列表
    （不进入任何锚点统计）；FLAG 夜进入但 ``flagged=True``。
    ``diagnostics`` 传空 dict 时按原因码累计计数，键为 accept / flag /
    delete / reason:not_worn / reason:fault / reason:impossible，供
    SubjectResult 诊断。normality_gate 本轮不接：缺多通道信号（见模块
    docstring）。
    """
    if state_df.empty:
        return []
    df = state_df.copy().sort_values("Start time")
    # 统一 dtype：state_value 可能是 object 字符串列，也可能是 pandas
    # nullable Int64（含 pd.NA）。to_numeric(errors="coerce") + float64 把
    # 非法值 / NA 一律变 NaN，后面所有 between 都不会抛 TypeError，NaN 也
    # 自然被 between 排除（不会变成 NA 掩码）。
    df["state_value"] = pd.to_numeric(
        df["state_value"], errors="coerce"
    ).astype("float64")
    asleep = df[df["state_value"].between(1, 3)]
    if asleep.empty:
        return []

    starts = asleep["Start time"].to_list()
    ends = asleep["End time"].to_list()
    block_of: list[int] = []
    block_start: list = []
    block_end: list = []
    prev_start = None
    for s, e in zip(starts, ends):
        if prev_start is None or (s - prev_start).total_seconds() > 3600:
            block_start.append(s)
            block_end.append(e)
            block_of.append(len(block_end) - 1)
        else:
            block_end[-1] = max(block_end[-1], e)
            block_of.append(len(block_end) - 1)
        prev_start = s

    n_blocks = len(block_end)
    sleep_h = [0.0] * n_blocks
    for i, b in enumerate(block_of):
        sleep_h[b] += _hours_between(starts[i], ends[i])

    # 逐夜质量：覆盖缺口（missing）与物理不可能行（impossible）
    covered = [0.0] * n_blocks
    impossible = [False] * n_blocks
    has_state = "state_value" in df.columns
    for i, (bs, be) in enumerate(zip(block_start, block_end)):
        seg = df[(df["End time"] > bs) & (df["Start time"] < be)]
        for row_start, row_end in zip(seg["Start time"], seg["End time"]):
            overlap = min(row_end, be) - max(row_start, bs)
            covered[i] += max(overlap.total_seconds(), 0.0) / 3600.0
        if has_state:
            # state_value 已在入口统一成 float64（非法值 / NA → NaN）。仍显式
            # 查 isna()：~between(...).any() 对 NaN 的语义随 dtype 变，单靠它
            # 会在 nullable 列上被 skipna 跳过。
            sv = seg["state_value"]
            # 为 NaN / 不在 0–3，或时间戳倒序 → 物理不可能值，整夜交有效性门判 DELETE。
            if sv.isna().any() or (~sv.between(0, 3)).any() or (
                seg["Start time"] >= seg["End time"]
            ).any():
                impossible[i] = True

    wake = df[df["Sleep state"] == "wakeup"]
    waso = [0.0] * n_blocks
    awakenings = [0] * n_blocks
    if not wake.empty:
        ws = wake["Start time"].to_list()
        we = wake["End time"].to_list()
        boundaries = block_start
        for s, e in zip(ws, we):
            b = _bisect_block(boundaries, s)
            if b < 0 or s < block_start[b] or s >= block_end[b]:
                continue
            dur_min = _hours_between(s, e) * 60.0
            waso[b] += dur_min
            if dur_min >= MIN_AWAKENING_MIN:
                awakenings[b] += 1

    out: list[NightStats] = []
    for b in range(n_blocks):
        dur = _hours_between(block_start[b], block_end[b])
        if dur < MIN_MAIN_SLEEP_H:
            continue
        missing = 1.0 - min(covered[b] / dur, 1.0)
        artifact = 0.0  # 无方差通道：恒 0 的诚实近似（见 docstring）
        res = validity_gate(
            missing_rate=missing,
            artifact_rate=artifact,
            impossible_value=impossible[b],
        )
        _bump(diagnostics, "accept" if res.decision == GateDecision.ACCEPT
              else ("flag" if res.decision == GateDecision.FLAG else "delete"))
        if res.reason_code:
            _bump(diagnostics, f"reason:{res.reason_code}")
        if res.decision == GateDecision.DELETE:
            continue  # DELETE 夜不进入锚点统计
        out.append(
            NightStats(
                bed_clock=_clock_hour(block_start[b]),
                wake_clock=_clock_hour(block_end[b]),
                duration_h=dur,
                efficiency=sleep_h[b] / dur,
                waso_min=waso[b],
                awakenings=awakenings[b],
                missing_rate=round(missing, 4),
                artifact_rate=artifact,
                impossible_value=impossible[b],
                flagged=res.decision == GateDecision.FLAG,
                gate_reason_code=res.reason_code,
                gate_note=res.note,
            )
        )
    return out


def _bisect_block(boundaries, ts) -> int:
    """二分查找 ``ts`` 落在哪个块起点之后（返回块下标；早于首块返回 -1）。"""
    lo, hi = 0, len(boundaries)
    while lo < hi:
        mid = (lo + hi) // 2
        if boundaries[mid] <= ts:
            lo = mid + 1
        else:
            hi = mid
    return lo - 1


def nap_minutes_per_day(state_df, nights: list[NightStats] | None = None) -> float:
    """日间小睡（07–21 点之间、短于主睡段的睡眠块）的日均分钟数。

    分母是「含夜记录的天数」：按与 ``night_stats`` 相同的「起始差 > 3600 s」
    口径切块，块长 ≥ 2 h 即一夜，取各夜**起始日期**去重计数。
    为什么不用日历日数（逐行 ``dt.normalize().nunique()``）：一夜跨两个
    日历日时（如 23:00–07:00），同一夜的分期行会落在两天，分母 ≈ 2×夜数，
    日均小睡被低估近一半。无夜记录时退回日历日数（≥1），避免除零。

    ``nights`` 参数保留签名兼容（NightStats 无日期字段，当前不参与分母
    计算）。只统计短于主睡段（< 2 h）的睡眠块；当天没有主睡段时，短块
    仍按日间小睡计（真实设备的「未佩戴」无法与「白天睡」区分，文档已写明）。
    """
    if state_df.empty:
        return float("nan")
    df = state_df.copy()
    # 与 night_stats 同一入口归一：字符串列 / nullable NA 在这里也会让
    # between(1,3) 抛 TypeError 或漏判（见 night_stats 注释）。
    df["state_value"] = pd.to_numeric(
        df["state_value"], errors="coerce"
    ).astype("float64")
    asleep = df[df["state_value"].between(1, 3)].sort_values("Start time")
    if asleep.empty:
        return float("nan")

    # 分母：含夜记录的天数（同 night_stats 口径切块，块起始日期去重）
    night_dates: set = set()
    prev_start = None
    b_start = b_end = None
    for s, e in zip(asleep["Start time"], asleep["End time"]):
        if prev_start is None or (s - prev_start).total_seconds() > 3600:
            if b_start is not None and _hours_between(b_start, b_end) >= MIN_MAIN_SLEEP_H:
                night_dates.add(b_start.normalize())
            b_start, b_end = s, e
        else:
            b_end = max(b_end, e)
        prev_start = s
    if b_start is not None and _hours_between(b_start, b_end) >= MIN_MAIN_SLEEP_H:
        night_dates.add(b_start.normalize())
    days = len(night_dates) or max(state_df["Start time"].dt.normalize().nunique(), 1)

    lo, hi = NAP_WINDOW
    total = 0.0
    for s, e in zip(asleep["Start time"], asleep["End time"]):
        dur_h = _hours_between(s, e)
        if dur_h >= MIN_MAIN_SLEEP_H:
            continue
        clock = _clock_hour(s)
        if not (lo <= clock < hi):
            continue
        total += dur_h * 60.0
    return total / days


def rest_activity(hourly_steps) -> tuple[float, float, float]:
    """M10 / L5 / RA（相对振幅）——非参数节律指标。

    ``hourly_steps`` 为按小时重采样的步数序列（NaN 表示缺测）。RA = (M10 − L5)/(M10 + L5)。
    有效小时不足 72 时返回 NaN，避免用一两天的数据算昼夜振幅。
    """
    y = np.asarray(hourly_steps, dtype=float)
    ok = np.isfinite(y)
    if ok.sum() < 72:
        return (float("nan"), float("nan"), float("nan"))
    v = y.copy()
    v[~ok] = np.nanmean(y[ok])
    m10 = max(np.convolve(v, np.ones(10) / 10.0, mode="valid"))
    l5 = min(np.convolve(v, np.ones(5) / 5.0, mode="valid"))
    # 步数在夜间恒 0 → L5 = 0 → RA 饱和到 1.0，失去区分度（与 Issue 5 的结论一致）。
    # 这时 RA 记为 NaN 并标「不可用」，绝不当成「振幅正常」（见 outputs 说明）。
    ra = (m10 - l5) / (m10 + l5) if (m10 + l5) > 0 and l5 > 0 else float("nan")
    return (float(m10), float(l5), float(ra))


def split_ra(hourly_steps, baseline_frac: float = 0.6) -> tuple[float, float]:
    """按前 60% / 后 40% 日历时间拆分，返回 (基线 RA, 当前 RA)。"""
    y = np.asarray(hourly_steps, dtype=float)
    cut = int(len(y) * baseline_frac)
    _, _, base = rest_activity(y[:cut])
    _, _, cur = rest_activity(y[cut:])
    return (base, cur)


def build_nights_list(nights: list[NightStats]) -> list[SleepNight]:
    """转成 ``sensing.anchors`` 期望的逐夜结构（用于行为锚换算）。"""
    return [
        SleepNight(
            bed=n.bed_clock,
            wake=n.bed_clock + n.duration_h,
            sleep_efficiency=n.efficiency,
            waso_min=n.waso_min,
            awakenings=float(n.awakenings),
        )
        for n in nights
    ]


def split_nights(nights: list[NightStats], frac: float = 0.6) -> tuple[list[NightStats], list[NightStats]]:
    """按日历时间把夜分成「基线（前 60%）」与「当前（后 40%）」两段。"""
    cut = max(int(len(nights) * frac), 1)
    return nights[:cut], nights[cut:]


def base_cbtmin(nights: list[NightStats], frac: float = 0.6) -> float:
    """基线段的 CBTmin 代理（多夜圆周中位数）。"""
    base, _ = split_nights(nights, frac)
    return circular_median([n.cbtmin_proxy for n in base])


def p90(values) -> float:
    vals = [float(v) for v in values if np.isfinite(v)]
    if not vals:
        return float("nan")
    return float(np.percentile(vals, 90))


def subject_summary(
    pid: str,
    nights: list[NightStats],
    naps: float,
    ra_base: float,
    ra_cur: float,
    diagnostics: dict | None = None,
) -> dict:
    """把逐夜量与振幅汇总成一个受试者的描述量。

    ``diagnostics``：逐夜有效性门的原因码计数（``night_stats`` 的
    ``diagnostics`` 出参），原样并入返回 dict 的 ``diagnostics`` 键，
    供 SubjectResult 诊断使用（normality_gate 未接，计数只来自有效性门）。
    """
    if not nights:
        return {}
    mid, spread = sleep_midpoint(build_nights_list(nights))
    out = {
        "pid": pid,
        "n_nights": len(nights),
        "n_days": None,
        "midpoint_clock": round(mid % 24, 2),
        "midpoint_sd_h": round(spread, 2),
        "efficiency": round(mean(n.efficiency for n in nights), 3),
        "waso_min": round(mean(n.waso_min for n in nights), 1),
        "awakenings": round(mean(n.awakenings for n in nights), 1),
        "nap_min_per_day": round(naps, 1) if np.isfinite(naps) else float("nan"),
        "ra_baseline": round(ra_base, 3) if np.isfinite(ra_base) else float("nan"),
        "ra_current": round(ra_cur, 3) if np.isfinite(ra_cur) else float("nan"),
        "cbtmin_proxy": round(circular_median([n.cbtmin_proxy for n in nights]), 2),
    }
    if diagnostics is not None:
        out["diagnostics"] = dict(diagnostics)
    return out


def classify(
    pid: str,
    nights: list[NightStats],
    naps: float,
    ra_base: float,
    ra_cur: float,
    cohort_cbtmin: float,
) -> dict:
    """按 decision.phenotyping 的三维规则给真实受试者分型（方向相对队列中位数）。"""
    if not nights:
        return {}
    from ..sensing.anchors import _wrap_pm  # 圆周差，避免另写一套

    base, current = split_nights(nights)
    if not current:
        current = base
    # 方向用**基线窗**（干预前/长期相位），与 planner 的说明一致；用当前窗
    # 会把需要纠正的偏移吃掉一部分（见 decision/planner.py 的 note）。
    mid, spread = sleep_midpoint(build_nights_list(base))
    subj_cbtmin = circular_median([n.cbtmin_proxy for n in base])
    offset = _wrap_pm(subj_cbtmin - cohort_cbtmin, 24.0)
    # 参照是队列中位数（人群参照），不是个体目标相位：比较「个体 vs 人群」时应
    # 用本人逐夜 SD 归一，而不是均值的 SE——用 SE 会把几乎所有人都判成「显著偏离」
    # （n 越大越显著），那是统计单位错误。方向只在「相对队列」的意义上成立，
    # 不能当作临床分型（临床分型要 CBTmin 目标基线，真实数据没有）。
    se = spread
    direction = DirectionInput(offset_hours=offset, spread_hours=max(se, 1e-3))

    eff = mean(n.efficiency for n in current)
    waso = mean(n.waso_min for n in current)
    awk = mean(n.awakenings for n in current)
    feats = FeatureInput(
        sleep_efficiency=eff,
        sleep_efficiency_baseline=mean(n.efficiency for n in base),
        waso_min=waso,
        waso_p90=p90([n.waso_min for n in base]),
        awakenings=awk,
        awakenings_p90=p90([n.awakenings for n in base]),
        nap_min=naps,
        nap_p90=p90([naps]),  # 单个受试者只有日均值，p90 退化为该值
        amplitude=ra_cur if np.isfinite(ra_cur) else float("nan"),
        amplitude_baseline=ra_base if np.isfinite(ra_base) else float("nan"),
    )
    key, reasons = phenotype(direction, feats)
    return {
        "pid": pid,
        "phenotype": key,
        "direction_offset_h": round(offset, 3),
        "direction_spread_h": round(float(se), 3),
        "cbtmin_proxy": round(subj_cbtmin, 2),
        "reasons": ";".join(reasons) if reasons else "",
    }
