"""用真实数据（RESILIENT）生成方案卡片 —— A2 复核实证 + Issue 5 的数据驱动分型。

数据不入库：用 ``--data`` 指向本机 ``Sleepmat_Watch_Data/`` 根目录。

与旧版的区别（Issue 5）
----------------------
分型的每个维度都由真实数据算，**没有写死值、没有 --scenario 覆盖**：

| 维度 | 数据来源 |
|---|---|
| 方向 | 逐夜锚点 → ``offset / 逐夜离散度(SD)``，只用随机误差判方向，偏倚不参与分类 |
| 碎片化 | ``Sleep_state`` 的睡眠效率 / WASO / 觉醒次数，阈值来自 ``gates.Baseline`` |
| 低振幅 | ``ScanWatch_Steps`` 的日尺度相对振幅 RA = (M10−L5)/(M10+L5) |
| 小睡 | 主睡段以外、时长 < 2 h 的睡眠块 |

刻意保持窄：只用行为族锚点（数据无体温列），温度族不参与。

复审 #35/#36 后的固定口径
------------------------
- ``--tendency`` 是**干预前**固有倾向，由病史给出，默认 typical；不拿当次 CBTmin
  反推（那会让基线跟着患者跑，实测 4.00 h → 前移 0.50 h、4.01 h → 后移 0.24 h）。
- 缺失率 = 1 − 有效夜数 / 观测日历跨度天数，传给 ``degrade`` **只作信息记录**
  （进 note 文案，不触发降级）。降级只由 σ_tau 触发（ADR-0004 语义）：safe
  仅当 σ_tau ≥ 3.0；DELETE 夜的剔除由逐夜有效性门（``validity_gate``）负责，
  缺失率不再另设降级分支。冻结文案按实际触发条件生成，safe 只写 σ_tau 一条，
  不再写「或缺失率 > 50%」。
- 振幅不可用时传 ``None``，依据写「未参与」，不再两边都置 1.0 后写「三维均在阈内」。
- 方向分母是逐夜离散度 **SD**，全链字段名 ``spread_hours``，不叫 SE。

用法::

    python scripts/plan_real.py --data <本机数据根目录>/Sleepmat_Watch_Data \
        --pids 02d20bbd 031b4af5 0b918943 --tendency typical --out outputs/real_cards
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from adlight.config import DEFAULT_CONFIG, bias_upper, target_cbtmin_clock  # noqa: E402
from adlight.decision import planner  # noqa: E402
from adlight.decision.features import m10_l5, relative_amplitude  # noqa: E402
from adlight.decision.gates import Baseline, degrade  # noqa: E402
from adlight.decision.phenotyping import DirectionInput, FeatureInput, phenotype, strategy  # noqa: E402
from adlight.sensing import anchors, readers  # noqa: E402
from adlight.validation import error_budget  # noqa: E402


def _baseline_upper(values: list[float]) -> tuple[float, float]:
    """返回 (中位数, 上界)。上界取四分位带上沿；样本不足时退回最大值。"""
    if not values:
        return 0.0, 0.0
    b = Baseline()
    for i, v in enumerate(values):
        b.add(float(i), float(v))
    point = b.point() or 0.0
    band = b.band()
    upper = band[1] if band else max(values)
    return float(point), float(upper)


def _blocks(state) -> list[tuple[object, object, float]]:
    """把 epoch 级睡眠分期聚成块：(start, end, 时长h)，含小睡。

    切块规则：相邻 epoch 间隔 > 1 h 视为新块。由此得到的日小睡总量是**上界**——
    同一日内被短觉醒隔开的多个睡眠块会各自计块并累加，设备半天无记录的日子
    也按完整日计入。口径见 outputs/real_cards/README.md，不在此处改数据。
    """
    asleep = state[state["state_value"].between(1, 3)]
    if asleep.empty:
        return []
    gaps = asleep["Start time"].diff().dt.total_seconds().fillna(1e9) > 3600
    out = []
    for _, g in asleep.assign(block=gaps.cumsum()).groupby("block"):
        start, end = g["Start time"].min(), g["End time"].max()
        out.append((start, end, (end - start).total_seconds() / 3600.0))
    return out


def _daily_activity(p: readers.Participant, tz: str) -> dict[object, float]:
    """每个自然日的相对振幅 RA（数据不足的日子不返回）。"""
    steps = p.steps(tz=tz)
    if steps.empty:
        return {}
    steps = steps.assign(day=steps["Steps Timestamp"].dt.date, hour=steps["Steps Timestamp"].dt.hour)
    per_day: dict[object, list[float]] = {}
    for (day, _hour), v in steps.groupby(["day", "hour"])["Steps"].sum().items():
        per_day.setdefault(day, []).append(float(v))
    hourly: dict[object, list[float]] = {d: [0.0] * 24 for d in per_day}
    for (day, hour), v in steps.groupby(["day", "hour"])["Steps"].sum().items():
        hourly[day][int(hour)] = float(v)
    out: dict[object, float] = {}
    for day, bins in hourly.items():
        m10, l5 = m10_l5(bins)
        # L5 = 0 说明夜间步数全为 0，RA 被钉在 1.0（饱和），此时该维度不可用
        if l5 <= 0:
            continue
        ra = relative_amplitude(bins)
        if ra is not None:
            out[day] = ra
    return out


def _missing_rate(df) -> float:
    """有效夜数相对观测日历跨度的缺失比例。

    口径：跨度 = 首夜日期到末夜日期的自然日数（含首尾）；跨度内没有有效夜
    的日子算缺失。数据只覆盖部分日期时不外推到跨度之外。
    """
    first_day = df["start"].min().date()
    last_day = df["start"].max().date()
    span_days = (last_day - first_day).days + 1
    return max(0.0, 1.0 - len(df) / max(span_days, 1))


def build_card(p: readers.Participant, tz: str, cfg=DEFAULT_CONFIG,
               tendency: str = "typical") -> dict:
    df = p.nights(tz=tz)
    if df.empty or len(df) < 3:
        return {"pid": p.pid, "error": f"有效夜数不足（{len(df)} < 3），无法估计相位"}

    state = p.sleep_state(tz=tz)
    nights, waso, awake_n = [], [], []
    for _, r in df.iterrows():
        bed = (r["start"].hour + r["start"].minute / 60.0) % 24
        dur = float(r["duration_h"])
        nights.append(anchors.SleepNight(bed=bed, wake=bed + dur, sleep_efficiency=float(r["sleep_efficiency"])))
        seg = state[(state["Start time"] >= r["start"]) & (state["End time"] <= r["end"])]
        wake_seg = seg[seg["state_value"] == 0]
        waso.append(float((wake_seg["End time"] - wake_seg["Start time"]).dt.total_seconds().sum()) / 60.0)
        awake_n.append(float(len(wake_seg)))

    est = anchors.behavioral_estimate(nights, cfg)
    bed_clock = anchors.circular_median([n.bed for n in nights])
    sleep_end = statistics.fmean(n.duration for n in nights)

    # 方向：分母用「逐夜估计的离散度 SD」——个体随机波动，不含系统偏倚
    # （用均值的标准误 σ/√n 会随夜数趋近 0，导致任何偏移都被判成 delayed）
    per_night_cbt = [(n.wake - 2.0) % 24.0 for n in nights]
    center = anchors.circular_median(per_night_cbt)
    spread = (sum((((v - center + 12.0) % 24.0) - 12.0) ** 2 for v in per_night_cbt)
              / max(len(per_night_cbt) - 1, 1)) ** 0.5
    spread_dir = max(spread, cfg.confidence.sigma_floor)

    # 倾向由调用方（病史）给出，不用当次估计反推
    offset = planner.phase_offset(est.cbtmin, tendency, cfg)

    # 碎片化：阈值来自正式基线
    se_point, se_upper = _baseline_upper([n.sleep_efficiency for n in nights])
    waso_point, waso_upper = _baseline_upper(waso)
    awake_point, awake_upper = _baseline_upper(awake_n)

    # 小睡：主睡段以外、< 2 h 的块，按日聚合后取 90 分位
    blocks = _blocks(state)
    main_blocks = [(s, e) for s, e, dur in blocks if dur >= 2.0]
    daily_naps: dict[object, float] = {}
    for start, end, dur in blocks:
        if dur >= 2.0:
            continue
        # 与主睡段重叠的短块是夜间碎片，不是小睡
        if any(start < me and end > ms for ms, me in main_blocks):
            continue
        daily_naps[start.date()] = daily_naps.get(start.date(), 0.0) + dur * 60.0
    nap_days = sorted(daily_naps.items())
    nap_history = [v for _d, v in nap_days[:-1]] if len(nap_days) > 1 else []
    nap_last = nap_days[-1][1] if nap_days else 0.0
    nap_p90 = (
        statistics.quantiles(nap_history, n=10)[8]
        if len(nap_history) >= 5
        else (max(nap_history) if nap_history else 0.0)
    )

    # 低振幅：日尺度 RA，基线取前 7 个有效日，当前取最后 3 个有效日
    ra_by_day = _daily_activity(p, tz)
    ra_days = sorted(ra_by_day.items())
    ra_base = statistics.median([v for _d, v in ra_days[:7]]) if len(ra_days) >= 7 else None
    ra_now = statistics.median([v for _d, v in ra_days[-3:]]) if ra_days else None
    amp_available = ra_now is not None and ra_base is not None

    feat = FeatureInput(
        sleep_efficiency=nights[-1].sleep_efficiency,
        sleep_efficiency_baseline=se_point,
        waso_min=waso[-1],
        waso_p90=waso_upper,
        awakenings=awake_n[-1],
        awakenings_p90=awake_upper,
        nap_min=nap_last,
        nap_p90=nap_p90,
        # 不可用时传 None，由 phenotyping 写「振幅不可用，未参与」
        amplitude=ra_now if amp_available else None,
        amplitude_baseline=ra_base if amp_available else None,
    )
    ph, reasons = phenotype(DirectionInput(offset, max(spread_dir, cfg.confidence.sigma_floor)), feat)

    b = bias_upper(ph, cfg)
    sigma_rand = cfg.anchor.sigma_behavioral
    tau_sigma = error_budget.tau_sigma(b, sigma_rand, len(nights))
    # 与 cli.assemble 同口径：量化后的 σ_tau 同时传给 degrade 与 NightContext，
    # 避免各自 round 造成档位不一致（见 cli.py 注释）。离线卡片不单独调状态判定（由 build_plan 内的四状态判定给出）。
    tau_sigma_disp = round(tau_sigma, 3)
    missing_rate = _missing_rate(df)
    deg = degrade(missing_rate=missing_rate, tau_sigma=tau_sigma_disp, cfg=cfg)
    freeze_triggers = []
    # 与新 degrade 语义对齐：safe 只由 σ_tau ≥ 3.0 触发（deg.level == "safe"
    # 即 σ_tau ≥ 3.0）；missing_rate 只作信息记录（degrade 的 note 已含
    # 「仅记录，不触发降级」），不进 freeze_triggers
    if deg.level == "safe":
        freeze_triggers.append(f"σ_tau = {tau_sigma_disp:.3f} h")

    night = planner.NightContext(
        cbtmin=(est.cbtmin - bed_clock) % 24.0,
        sleep_end=round(sleep_end, 2),
        bed_clock=round(bed_clock, 2),
        phenotype=ph,
        spread_hours=round(max(spread_dir, cfg.confidence.sigma_floor), 3),
        offset=round(offset, 3),
        tau_sigma=tau_sigma_disp,
        degradation=deg.level,
        missing_rate=round(missing_rate, 3),
    )
    plan = planner.build_plan(night, cfg, date=date.today().isoformat())

    return {
        "pid": p.pid,
        "n_nights": len(nights),
        "inputs": {
            "cbtmin_clock": round(est.cbtmin, 3),
            "bed_clock": round(bed_clock, 3),
            "sleep_end_h": round(sleep_end, 2),
            "tendency": tendency,
            "tendency_source": "调用方传入的干预前固有倾向（--tendency），非当次估计反推",
            "target_baseline_clock": round(target_cbtmin_clock(tendency, cfg), 3),
            "offset_h": round(offset, 3),
        },
        "features": {
            "direction_spread_h": round(spread_dir, 3),
            "sleep_efficiency_last": round(nights[-1].sleep_efficiency, 3),
            "sleep_efficiency_baseline": round(se_point, 3),
            "waso_min_last": round(waso[-1], 1),
            "waso_upper": round(waso_upper, 1),
            "awakenings_last": awake_n[-1],
            "awakenings_upper": round(awake_upper, 1),
            "nap_min_last": round(nap_last, 1),
            "nap_min_p90": round(nap_p90, 1),
            "relative_amplitude": None if ra_now is None else round(ra_now, 4),
            "relative_amplitude_baseline": None if ra_base is None else round(ra_base, 4),
            "n_ra_days": len(ra_days),
            "amplitude_note": None if amp_available else "L5=0 或有效日不足（RA 饱和/覆盖不足），振幅维度不可用",
        },
        "phenotype": {"key": ph, "reasons": reasons, "strategy": strategy(ph)},
        "degradation": {
            "level": deg.level,
            "note": deg.note,
            "missing_rate": round(missing_rate, 3),
            "freeze_triggers": freeze_triggers,
        },
        "plan": {
            "give_light": plan.give_light,
            "reason": plan.reason,
            "clock": plan.clock_block(night),
            "dose_kedi_h": plan.dose,
            "duration_min": plan.duration_min,
            "predicted_shift": plan.predicted_shift,
            "target_shift": plan.target_shift,
            "mode": plan.mode,
            "confidence": plan.confidence,
            "constraints": plan.constraints,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="Sleepmat_Watch_Data 根目录")
    ap.add_argument("--pids", nargs="+", default=None, help="参与者 id；不填则取前 3 个")
    ap.add_argument("--tendency", choices=("early", "typical", "late"), default="typical",
                    help="干预前固有倾向，由病史给出；不拿当次估计反推")
    ap.add_argument("--tz", default="Europe/London", help="数据时区")
    ap.add_argument("--out", type=Path, default=None, help="输出目录（每个 pid 一个 json）")
    args = ap.parse_args()

    participants = readers.discover(args.data)
    if not participants:
        print(f"未在 {args.data} 下找到参与者目录", file=sys.stderr)
        return 2

    if args.pids:
        known = {p.pid for p in participants}
        unknown = [x for x in args.pids if x not in known]
        if unknown:
            sample = ", ".join(sorted(known)[:10])
            print(f"未知 pid：{', '.join(unknown)}；可用 id（前 10）：{sample}", file=sys.stderr)
            return 2
        chosen = [p for p in participants if p.pid in set(args.pids)]
    else:
        chosen = participants[:3]

    cards = []
    n_errors = 0
    for p in chosen:
        # 逐受试者隔离：单个失败输出 error 卡片，不让整个批次崩掉
        try:
            card = build_card(p, args.tz, tendency=args.tendency)
        except Exception as exc:  # noqa: BLE001 —— 批量生成时单例失败不应中断
            card = {"pid": p.pid, "error": f"build_card 失败：{exc}"}
            n_errors += 1
        cards.append(card)
        print(json.dumps(card, ensure_ascii=False, indent=2))

    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        for card in cards:
            (args.out / f"{card['pid']}.json").write_text(
                json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        print(f"\nwritten: {args.out}")
    return 1 if n_errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
