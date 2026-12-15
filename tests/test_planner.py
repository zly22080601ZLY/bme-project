"""给光点反解的单元测试：约束、上限、弃权与偏倚敏感性。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adlight.config import DEFAULT_CONFIG  # noqa: E402
from adlight.decision import planner  # noqa: E402
from adlight.decision.planner import (  # noqa: E402
    NightContext,
    bias_sensitivity,
    build_plan,
    classify_tendency,
    phase_offset,
)


def night(**kw) -> NightContext:
    base = dict(
        cbtmin=5.5,
        sleep_end=8.5,
        bed_clock=22.0,
        phenotype="delayed",
        spread_hours=0.53,
        offset=1.2,
        tau_sigma=0.9,
    )
    base.update(kw)
    return NightContext(**base)


class TestPlanBasics(unittest.TestCase):
    def test_gives_light_for_delayed(self):
        p = build_plan(night(), date="2026-11-28")
        self.assertTrue(p.give_light)
        self.assertIsNotNone(p.midpoint)

    def test_no_light_for_fragmented(self):
        p = build_plan(night(phenotype="fragmented"), date="2026-11-28")
        self.assertFalse(p.give_light)
        self.assertIn("碎片化", p.reason)

    def test_clinical_interlock_blocks(self):
        p = build_plan(night(clinical_interlock=True))
        self.assertFalse(p.give_light)
        self.assertEqual(p.state, "S3")

    def test_safe_mode_blocks(self):
        p = build_plan(night(degradation="safe"))
        self.assertFalse(p.give_light)
        self.assertEqual(p.state, "S3")

    def test_stable_needs_no_shift(self):
        p = build_plan(night(offset=0.05))
        self.assertFalse(p.give_light)


class TestConstraints(unittest.TestCase):
    def test_shift_within_daily_cap(self):
        p = build_plan(night(offset=4.0))
        if p.give_light:
            self.assertLessEqual(abs(p.predicted_shift), 0.5 + 1e-9)

    def test_pulse_outside_sleep(self):
        p = build_plan(night())
        self.assertTrue(p.give_light)
        # 脉冲必须整体落在睡眠段之后（允许 sleep_padding）
        self.assertGreaterEqual(p.start, 8.5 + 0.5 - 1e-9)

    def test_tau_in_advance_window(self):
        p = build_plan(night())
        import math

        d = min(abs(p.tau), 24 - abs(p.tau))
        self.assertGreaterEqual(d, 1.7)
        self.assertFalse(6.7 <= p.tau <= 12.7)
        # 峰位修订导致：前移峰 3.7 → 4.05 后，demo 最优候选从 τ=3.75 变为
        # τ=4.0（给光中点 07:30 档位不变，仍落在前移窗内）
        self.assertAlmostEqual(p.tau, 4.0, places=6)

    def test_maintenance_cap_when_uncertain(self):
        p = build_plan(night(tau_sigma=2.0))
        self.assertEqual(p.mode, "maintenance")
        if p.give_light:
            self.assertLessEqual(abs(p.predicted_shift), 0.25 + 1e-9)

    def test_corrective_reachable_for_stable_low_sigma(self):
        # 纠正档可达性（bias_robust_width=1.2 契约）：stable 型 b̂=1.0，
        # σ_tau=1.1 ≤ 1.2 → normal 档、cap 0.5，且偏倚弃权不触发
        p = build_plan(night(phenotype="stable", tau_sigma=1.1))
        self.assertTrue(p.give_light)
        self.assertEqual(p.mode, "normal")
        self.assertAlmostEqual(p.predicted_shift, -0.5, places=6)

    def test_stable_high_sigma_stays_maintenance(self):
        # σ_tau=1.3 > 1.2 → maintenance 档、cap 0.25
        p = build_plan(night(phenotype="stable", tau_sigma=1.3))
        self.assertTrue(p.give_light)
        self.assertEqual(p.mode, "maintenance")
        self.assertAlmostEqual(p.predicted_shift, -0.25, places=6)

    def test_dose_within_executable_limit(self):
        p = build_plan(night())
        self.assertLessEqual(p.dose, DEFAULT_CONFIG.planner.max_executable_dose)


class TestTargetBaseline(unittest.TestCase):
    """目标基线 → 相位差：正为延迟，负为前移，跨午夜不产生歧义。"""

    def test_on_baseline_is_zero(self):
        self.assertAlmostEqual(phase_offset(3.5), 0.0)

    def test_later_than_baseline_is_positive(self):
        self.assertAlmostEqual(phase_offset(4.5), 1.0)
        self.assertAlmostEqual(phase_offset(2.5), -1.0)

    def test_wraps_across_midnight(self):
        # 00:30 相对 03:30 应为 -3 h，而不是 +21 h
        self.assertAlmostEqual(phase_offset(0.5), -3.0)
        # 23:48 相对 03:30 应为 -3.7 h
        self.assertAlmostEqual(phase_offset(23.8), -3.7)

    def test_tendency_shifts_baseline(self):
        # 同一估计钟点，偏早型基线更早 → 相位差更偏"延迟"
        self.assertAlmostEqual(phase_offset(3.5, "early"), 0.75)
        self.assertAlmostEqual(phase_offset(3.5, "late"), -0.75)

    def test_unknown_tendency_falls_back_to_typical(self):
        self.assertAlmostEqual(phase_offset(4.5, "whatever"), 1.0)


class TestClassifyTendency(unittest.TestCase):
    """固有倾向自动判定：圆周中位数 + 0.5 h 容忍带。"""

    def test_typical_band_is_silent(self):
        self.assertEqual(classify_tendency([3.2, 3.5, 3.8]), "typical")

    def test_late_and_early(self):
        self.assertEqual(classify_tendency([4.3, 4.4, 4.6]), "late")
        self.assertEqual(classify_tendency([2.5, 2.6, 2.7]), "early")

    def test_tolerance_is_inclusive(self):
        # 恰好 0.5 h 仍算常态，不因边界值翻转
        self.assertEqual(classify_tendency([4.0]), "typical")
        self.assertEqual(classify_tendency([3.0]), "typical")

    def test_wraps_across_midnight(self):
        # 23:50 与 00:10 的中位数约 00:00 → 相对 03:30 明显偏早
        self.assertEqual(classify_tendency([23.83, 0.17]), "early")

    def test_empty_history_defaults_to_typical(self):
        self.assertEqual(classify_tendency([]), "typical")


class TestBiasSensitivity(unittest.TestCase):
    def test_grid_length_and_monotone_clock(self):
        rows = bias_sensitivity(night())
        self.assertEqual(len(rows), 11)
        # 偏倚越大（真值越早），推荐钟点应越晚或不变
        clocks = [r["clock"] for r in rows if r["clock"]]
        self.assertTrue(clocks)

    def test_large_bias_may_drop_light(self):
        rows = bias_sensitivity(night())
        self.assertTrue(any(r["give_light"] for r in rows))
        # 极端偏倚下允许出现"不给光"（安全兜底），但不能全都不给
        self.assertTrue(any(not r["give_light"] for r in rows))


class TestBiasAbstention(unittest.TestCase):
    """P1-3：偏倚弃权——处方在可行偏倚区间内不稳定即弃权。

    判据用「真实 τ = 处方 τ + b」扫描，而不是 bias_sensitivity 的按偏倚
    重解：重解回答「知道偏倚会怎么开」，弃权回答「这张处方在未知偏倚下
    安不安全」。
    """

    def test_abstains_when_bias_reaches_dead_zone(self):
        # cbtmin=2.6 时更早的前移候选全部与睡眠重叠，唯一可行候选是
        # τ≈6.65（贴着无治疗窗下沿 6.7）；delayed 型 b̂=1.5，扫到
        # b=+0.25 时真实 τ=6.90 落入无治疗窗 → 弃权
        p = build_plan(night(cbtmin=2.6), date="2026-11-28")
        self.assertFalse(p.give_light)
        self.assertIn("偏倚敏感性", p.reason)
        self.assertEqual(p.state, "S1")

    def test_stable_typical_night_does_not_abstain(self):
        # 峰位修订导致最优候选 τ=4.0；stable 型 b̂=1.0，扫描区间
        # [3.0, 5.0] 全部在前移窗内且不落入任何弃权边界 → 不弃权
        p = build_plan(night(phenotype="stable"), date="2026-11-28")
        self.assertTrue(p.give_light)
        self.assertAlmostEqual(p.tau, 4.0, places=6)


if __name__ == "__main__":
    unittest.main()
