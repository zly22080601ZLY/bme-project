"""命令行入口。

    python -m bme_pro plan --demo --out ui/sample_plan.json
    python -m bme_pro plan --demo --no-thermal --bias 3.9
    python -m bme_pro curve

输出一份完整 JSON（供 UI 渲染）与可读文本卡片（供答辩演示）。
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date as _date
from pathlib import Path
from typing import Any

from . import __version__
from .config import DEFAULT_CONFIG, AppConfig, bias_upper, target_cbtmin_clock
from .decision import planner, prc_model as prc
from .decision.gates import degrade
from .decision.phenotyping import PHENOTYPES, phenotype, strategy
from .decision.state_machine import StateInput, next_state
from .validation import synthetic
from .sensing import anchors, thermal
from .validation import error_budget


# --------------------------------------------------------------------------- #
# 组装
# --------------------------------------------------------------------------- #
def assemble(
    *,
    nights: int = 7,
    bias: float | None = None,
    use_thermal: bool = True,
    offset: float | None = None,
    tendency: str = "typical",
    scenario: str = "delayed",
    seed: int = 42,
    cfg: AppConfig = DEFAULT_CONFIG,
) -> dict[str, Any]:
    subj = synthetic.make_subject(
        nights=nights,
        seed=seed,
        bed_clock=22.0,
        duration=8.5,
        true_cbtmin_clock=3.5,
        sleep_efficiency=0.78,
        fragmentation=0.5,
        with_thermal=use_thermal,
        cfg=cfg,
    )

    # --- 感知层 ---
    beh = anchors.behavioral_estimate(subj.nights, cfg)
    estimates = [beh]
    diag_notes: list[str] = []
    if use_thermal and subj.distal:
        thy = thermal.thermal_estimate(
            subj.distal,
            subj.proximal,
            sleep_start=0.0,
            sleep_end=subj.mean_duration,
            wake=subj.mean_duration,
            bed_clock=subj.bed_clock,
            cfg=cfg,
        )
        if thy:
            estimates.extend(thy)
        else:
            diag_notes.append("温度通道自检未通过，退回单族估计")
    est = anchors.fuse(estimates, cfg)

    # --- 目标基线 → 相位差（未显式指定 offset 时由基线算）---
    requested_tendency = tendency
    if tendency == "auto":
        # 仅演示用的代理：拿当次融合 CBTmin 反推倾向会自指（基线跟着患者跑），
        # 真实决策必须由调用方传干预前病史给出的 tendency；见 plan_real.py。
        tendency = planner.classify_tendency([est.cbtmin], cfg)
    baseline_clock = target_cbtmin_clock(tendency, cfg)
    if offset is None:
        offset = planner.phase_offset(est.cbtmin, tendency, cfg)

    # --- v2 三参照：φ / B_s（近 3 夜） / B_l（全部有效夜） / T ---
    from .circular import circular_median, wrap as _wrap24

    per_night_clocks = [anchors.behavioral_estimate([n], cfg).cbtmin for n in subj.nights]
    b_short = circular_median(per_night_clocks[-3:])
    b_long = circular_median(per_night_clocks)
    d1 = _wrap24(est.cbtmin - b_short)
    d2 = _wrap24(b_short - b_long)
    d3 = _wrap24(b_long - baseline_clock)

    # --- 分型 ---
    spread = 0.53
    d = {
        "offset_hours": offset,
        "spread_hours": spread,
    }
    from .decision.phenotyping import DirectionInput, FeatureInput

    f = FeatureInput(
        sleep_efficiency=subj.nights[-1].sleep_efficiency,
        sleep_efficiency_baseline=0.9,
        waso_min=subj.nights[-1].waso_min,
        waso_p90=60.0,
        awakenings=subj.nights[-1].awakenings,
        awakenings_p90=12.0,
        nap_min=40.0,
        nap_p90=90.0,
        amplitude=0.11,
        amplitude_baseline=0.14,
    )
    ph, reasons = phenotype(DirectionInput(d["offset_hours"], spread), f)
    if scenario != "auto":
        ph = scenario if scenario in PHENOTYPES else ph

    # --- 置信度与降级 ---
    b = bias if bias is not None else bias_upper(ph, cfg)
    sigma_rand = cfg.anchor.sigma_thermal if (use_thermal and len(estimates) > 1) else cfg.anchor.sigma_behavioral
    sigma_est = error_budget.tau_sigma(b, sigma_rand, nights)
    # 三处判据（degrade / next_state / build_plan）共用同一个量化后的 σ_tau：
    # 调用方若各自 round，1.2001 会被 planner 收成 1.2、degrade 仍按 1.2001，
    # 同一张卡出现「维持档 0.25 h」与「纠正档 0.5 h」。量化精度 0.001 h，
    # 与卡片展示口径一致。阈值读 cfg.planner.bias_robust_width，改 config 三处一起生效。
    tau_sigma_disp = round(sigma_est, 3)
    deg = degrade(missing_rate=0.18, tau_sigma=tau_sigma_disp, cfg=cfg)
    st, st_note = next_state(
        StateInput(
            nights_available=nights,
            missing_rate=0.18,
            tau_sigma=tau_sigma_disp,
        ),
        cfg,
    )
    # 误差预算「显示」口径：单夜 σ 用 assemble 产出的**融合锚 σ**（est.sigma，
    # anchors.fuse 的输出），不再按通道硬选 config.anchor.sigma_thermal(0.6)
    # 或 sigma_behavioral(1.45)。否则卡片上方「融合 CBTmin 的 σ」与下方
    # 误差预算表的 σ 是两套数，同一页两个口径。degrade / state_machine 仍用
    # sigma_rand（单夜随机 σ，决策判据），与本显示口径分开，参数不变。
    sigma_fused = est.sigma

    # --- 决策层：把融合结果换到「自就寝起」坐标系 ---
    cbtmin_t = (est.cbtmin - subj.bed_clock) % 24.0
    night = planner.NightContext(
        cbtmin=cbtmin_t,
        sleep_end=round(subj.mean_duration, 2),
        bed_clock=subj.bed_clock,
        phenotype=ph,
        spread_hours=spread,
        offset=offset,
        tau_sigma=tau_sigma_disp,
        degradation=deg.level,
        baseline_n=nights,
        d1=d1,
        d2=d2,
        d3=d3,
    )
    plan = planner.build_plan(night, cfg, date=_date.today().isoformat())

    # --- v2：照护者两次确认（演示默认执行）+ 执行确认门 ---
    from .caregiver import BaselineChoice, PlanConfirmation
    from .execution import light as _light

    _today = _date.today().isoformat()
    plan_confirmation = PlanConfirmation(date=_today, accepted=True)
    baseline_choice = BaselineChoice(date=_today)
    _start_clock = night.clock_str(plan.midpoint) if plan.midpoint is not None else "00:00"
    _run = _light.execute(plan, plan_confirmation, start_clock=_start_clock)

    # --- 敏感性、误差预算、曲线 ---
    sens = planner.bias_sensitivity(night, cfg)
    budget_rows = [
        dict(r.__dict__, **{}) for r in error_budget.budget_table(b, sigma_fused)
    ]
    curve = []
    for pt in prc.sample_curve(15, cfg.prc, dead_zone=cfg.planner.dead_zone, safety_zone=cfg.planner.safety_zone):
        curve.append(
            {
                "tau": round(pt.tau, 3),
                "clock": round((subj.bed_clock + cbtmin_t + pt.tau) % 24, 3),
                "shift": round(pt.shift, 4),
                "dead": pt.in_dead_zone,
                "safety": pt.near_cbtmin,
            }
        )

    payload: dict[str, Any] = {
        "meta": {
            "version": __version__,
            "generated": _date.today().isoformat(),
            "pid": subj.pid,
            "nights": nights,
            "use_thermal": use_thermal,
            "bed_clock": subj.bed_clock,
            "true_cbtmin_clock": subj.true_cbtmin_clock,
            "note": "合成数据仅作管线与下限验证，不得用于精度数字",
        },
        "target": {
            "tendency": tendency,
            "requested": requested_tendency,
            "cbtmin_clock": round(baseline_clock, 3),
            "offset_hours": round(offset, 3),
            "note": "目标基线为 SET 参照（老年常态 03:30），相位差 = 估计 − 基线",
        },
        "anchors": {
            "behavioral": _anchor_dict(beh),
            "thermal": [_anchor_dict(e) for e in estimates if e.family == "thermal"],
            "fused": {
                "cbtmin_clock": round(est.cbtmin, 3),
                "sigma_h": round(est.sigma, 3),
                "family": est.family,
                "consistent": est.consistent,
                "notes": est.notes + diag_notes,
            },
        },
        "phenotype": {
            "key": ph,
            "label": PHENOTYPES.get(ph, ph),
            "offset_hours": round(offset, 3),
            "reasons": reasons,
            "strategy": strategy(ph),
        },
        "state": {"code": st, "note": st_note},
        "degradation": {"level": deg.level, "note": deg.note, "factor": deg.factor},
        "plan": {
            "give_light": plan.give_light,
            "reason": plan.reason,
            "clock": plan.clock_block(night),
            "tau": round(plan.tau, 3) if plan.tau is not None else None,
            "dose_kedi_h": plan.dose,
            "duration_min": plan.duration_min,
            "illuminance_kedi": plan.illuminance_kedi,
            "predicted_shift": plan.predicted_shift,
            "target_shift": plan.target_shift,
            "confidence": plan.confidence,
            "mode": plan.mode,
            "constraints": plan.constraints,
            "alternatives": plan.alternatives,
        },
        "bias_sensitivity": sens,
        "caregiver": {
            "plan_confirmation": {
                "accepted": plan_confirmation.accepted,
                "reason": plan_confirmation.reason,
            },
            "baseline_choice": {"weights": dict(baseline_choice.weights)},
        },
        "execution": {
            "status": _run.status,
            "reason": _run.reason,
            "command": (
                None
                if _run.command is None
                else {
                    "start_clock": _run.command.start_clock,
                    "duration_min": _run.command.duration_min,
                    "illuminance_kedi": _run.command.illuminance_kedi,
                    "spectrum": _run.command.spectrum,
                    "ramp_seconds": _run.command.ramp_seconds,
                    "auto_off_min": _run.command.auto_off_min,
                    "cooldown_min": _run.command.cooldown_min,
                }
            ),
        },
        "budget": {
            "bias_h": round(b, 2),
            # 融合 σ 口径：见上文 sigma_fused 的注释（与 fused.sigma_h 同源）。
            "sigma_night_h": round(sigma_fused, 2),
            "table": budget_rows,
            "message": error_budget.bias_floor_message(b, cfg),
        },
        "curve": curve,
        "context": {
            "cbtmin_t": round(cbtmin_t, 3),
            "sleep_end_t": round(subj.mean_duration, 2),
            "dead_zone": cfg.planner.dead_zone,
            "safety_zone": cfg.planner.safety_zone,
            "peaks": {"advance": cfg.prc.advance_peak, "delay": cfg.prc.delay_peak},
        },
        "config": cfg.to_dict(),
    }
    return payload


def _anchor_dict(e: anchors.AnchorEstimate) -> dict[str, Any]:
    return {
        "cbtmin_clock": round(e.cbtmin, 3),
        "sigma_h": round(e.sigma, 3),
        "family": e.family,
        "method": e.method,
        "notes": list(e.notes),
    }


# --------------------------------------------------------------------------- #
# 文本卡片
# --------------------------------------------------------------------------- #
def render_text(p: dict[str, Any]) -> str:
    plan = p["plan"]
    lines: list[str] = []
    add = lines.append
    add(f"bme-pro {p['meta']['version']}  {p['meta']['pid']}  {p['meta']['generated']}")
    add("-" * 62)
    add(f"状态      {p['state']['code']}  {p['state']['note']}")
    add(f"降级      {p['degradation']['level']}  {p['degradation']['note']}")
    add(f"分型      {p['phenotype']['label']}（{p['phenotype']['key']}）")
    add(f"策略      {p['phenotype']['strategy']}")
    add("-" * 62)
    fused = p["anchors"]["fused"]
    add(f"CBTmin    {prc.hms(fused['cbtmin_clock'])}  σ = {fused['sigma_h']:.2f} h  ({fused['family']})")
    add(f"  行为锚  {prc.hms(p['anchors']['behavioral']['cbtmin_clock'])}  {p['anchors']['behavioral']['method']}")
    for t in p["anchors"]["thermal"]:
        add(f"  温度锚  {prc.hms(t['cbtmin_clock'])}  {t['method']}")
    tgt = p["target"]
    tag = tgt["tendency"] if tgt["requested"] == tgt["tendency"] else f"{tgt['requested']}→{tgt['tendency']}"
    add(f"  目标基线 {prc.hms(tgt['cbtmin_clock'])}（{tag}）→ 相位差 {tgt['offset_hours']:+.2f} h")
    add("-" * 62)
    if plan["give_light"]:
        c = plan["clock"]
        add(f"今日给光  {c['start']} – {c['end']}（中点 {c['midpoint']}）")
        add(f"  剂量    {plan['dose_kedi_h']:.2f} kEDI·h，{plan['duration_min']} min，"
            f"{plan['illuminance_kedi']:.1f} kEDI")
        add(f"  预测    Δφ̂ = {plan['predicted_shift']:+.2f} h（目标 {plan['target_shift']:+.2f} h）")
        add(f"  置信度  {plan['confidence']:.2f}    模式 {plan['mode']}")
        for c2 in plan["constraints"]:
            add(f"  · {c2}")
    else:
        add(f"今日不给光  {plan['reason']}")
    add("-" * 62)
    add("偏倚敏感性（真实相位相对估计值的偏移 → 推荐的给光中点）")
    for row in p["bias_sensitivity"]:
        mark = " " if row["give_light"] else "×"
        add(f"  b = {row['bias_h']:+.1f} h   {mark} {row['clock'] or '不给光':>6}   "
            f"Δφ̂ = {row['shift'] if row['shift'] is not None else 0:+.2f} h")
    add("-" * 62)
    add(f"误差预算  偏倚 b = {p['budget']['bias_h']:.2f} h，单夜 σ = {p['budget']['sigma_night_h']:.2f} h")
    add("  夜数    总误差    幅度损失")
    for r in p["budget"]["table"]:
        add(f"  {r['nights']:>3}     {r['sigma']:.2f} h    {r['loss'] * 100:5.1f}%")
    add(f"  → {p['budget']['message']}")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    # Windows 控制台常见 GBK 代码页：不可编码字符降级为 '?'，不让程序崩在打印上
    try:
        sys.stdout.reconfigure(errors="replace")  # type: ignore[union-attr]
        sys.stderr.reconfigure(errors="replace")  # type: ignore[union-attr]
    except Exception:
        pass

    ap = argparse.ArgumentParser(prog="bme-pro", description="准闭环光疗：给光方案反解")
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd")

    p_plan = sub.add_parser("plan", help="生成次日方案")
    p_plan.add_argument(
        "--demo",
        action="store_true",
        help="使用内置合成演示数据。真实数据输入尚未接入 CLI（见 scripts/plan_real.py），"
        "不带本开关时没有数据输入，直接报错退出。",
    )
    p_plan.add_argument("--nights", type=int, default=7)
    p_plan.add_argument("--bias", type=float, default=None, help="设定系统偏倚 b（h）")
    p_plan.add_argument("--no-thermal", action="store_true", help="不使用双点皮温")
    p_plan.add_argument(
        "--offset",
        type=float,
        default=None,
        help="相位差（h，正为延迟）；不填则由目标基线算（估计 CBTmin − 基线）",
    )
    p_plan.add_argument(
        "--tendency",
        choices=("auto", "early", "typical", "late"),
        default="typical",
        help="干预前固有节律倾向：early/typical/late 手动指定；auto=按估计相位自动判（仅演示用，会自指）",
    )
    p_plan.add_argument("--scenario", default="delayed", help="delayed|advanced|stable|fragmented|auto（仅演示用；真实数据路径不得覆盖分型）")
    p_plan.add_argument("--seed", type=int, default=42)
    p_plan.add_argument("--out", type=Path, default=None, help="写出 JSON（供 UI）")
    p_plan.add_argument("--quiet", action="store_true")

    sub.add_parser("curve", help="打印 PRC 采样表")

    args = ap.parse_args(argv)

    if args.cmd == "curve":
        print("tau(h)   clock_if_cbtmin_0  shift(h)  flag")
        for pt in prc.sample_curve(30):
            flag = "禁光" if pt.near_cbtmin else ("无治疗窗" if pt.in_dead_zone else "")
            print(f"{pt.tau:5.2f}   {prc.hms(pt.tau):>10}      {pt.shift:+.3f}   {flag}")
        return 0

    # --demo 是真实控制，不是死开关：assemble 只做合成数据演示，CLI 目前
    # 没有接入任何真实数据输入（真实数据管线在 scripts/plan_real.py）。
    # 不带 --demo 时必然没有数据输入，明确报错提示，而不是静默改用合成数据。
    if not getattr(args, "demo", False):
        ap.error(
            "当前 CLI 只实现了 --demo 内置合成演示数据路径；真实数据输入尚未接入"
            "（真实数据管线见 scripts/plan_real.py）。请加 --demo，或改用真实数据脚本。"
        )

    # 默认命令 = plan
    payload = assemble(
        nights=args.nights,
        bias=args.bias,
        use_thermal=not args.no_thermal,
        offset=args.offset,
        tendency=args.tendency,
        scenario=args.scenario,
        seed=args.seed,
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    if not args.quiet:
        print(render_text(payload))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
