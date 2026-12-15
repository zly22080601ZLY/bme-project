"""v2 四状态判定与三参照加权的单元测试（ADR-0008 / P2）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adlight.config import DEFAULT_CONFIG  # noqa: E402
from adlight.decision.modes import classify_state, three_reference_shift  # noqa: E402
from adlight.decision.planner import NightContext, build_plan, target_shift  # noqa: E402


class TestClassifyState(unittest.TestCase):
    def test_observe_when_baseline_short(self):
        md = classify_state(baseline_n=3, tau_sigma=0.9)
        self.assertEqual(md.state, "S0")
        self.assertIsNone(md.cap)

    def test_frozen_when_sigma_high(self):
        md = classify_state(baseline_n=7, tau_sigma=3.0)
        self.assertEqual(md.state, "S3")

    def test_frozen_when_quality_d(self):
        md = classify_state(baseline_n=7, tau_sigma=0.9, quality_grade="D")
        self.assertEqual(md.state, "S3")

    def test_maintenance_when_sigma_above_width(self):
        md = classify_state(baseline_n=7, tau_sigma=1.3)
        self.assertEqual(md.state, "S2")
        self.assertEqual(md.cap, DEFAULT_CONFIG.planner.maintenance_cap)

    def test_maintenance_when_drift(self):
        md = classify_state(baseline_n=7, tau_sigma=0.9, drift_se=1.2)
        self.assertEqual(md.state, "S2")

    def test_normal(self):
        md = classify_state(baseline_n=7, tau_sigma=0.9, drift_se=0.5)
        self.assertEqual(md.state, "S1")
        self.assertEqual(md.cap, DEFAULT_CONFIG.planner.max_shift_per_day)

    def test_priority_frozen_over_observe(self):
        md = classify_state(baseline_n=3, tau_sigma=0.9, clinical_interlock=True)
        self.assertEqual(md.state, "S3")

    def test_priority_observe_over_maintenance(self):
        md = classify_state(baseline_n=3, tau_sigma=2.0)
        self.assertEqual(md.state, "S0")


class TestThreeReference(unittest.TestCase):
    def test_zero(self):
        self.assertAlmostEqual(three_reference_shift(0.0, 0.0, 0.0), 0.0)

    def test_weights_sum_to_one(self):
        p = DEFAULT_CONFIG.planner
        self.assertAlmostEqual(p.w_fluct + p.w_drift + p.w_target, 1.0)

    def test_all_late_advances_by_weighted_sum(self):
        # d1=d2=d3=0.5 → 0.5·(w1+w2+w3) = 0.5，未超 cap
        want = three_reference_shift(0.5, 0.5, 0.5)
        self.assertAlmostEqual(want, -0.5)

    def test_clamped_to_cap(self):
        want = three_reference_shift(3.0, 3.0, 3.0)
        self.assertAlmostEqual(want, -DEFAULT_CONFIG.planner.max_shift_per_day)

    def test_weights_differ_by_component(self):
        only_d1 = three_reference_shift(0.5, 0.0, 0.0)
        only_d3 = three_reference_shift(0.0, 0.0, 0.5)
        self.assertLess(abs(only_d1), abs(only_d3))
        self.assertAlmostEqual(only_d1, -0.5 * DEFAULT_CONFIG.planner.w_fluct)
        self.assertAlmostEqual(only_d3, -0.5 * DEFAULT_CONFIG.planner.w_target)


class TestPlannerV2(unittest.TestCase):
    def _night(self, **kw) -> NightContext:
        base = dict(
            cbtmin=5.5,
            sleep_end=8.5,
            bed_clock=22.0,
            phenotype="delayed",
            spread_hours=0.53,
            offset=1.2,
            tau_sigma=0.9,
            baseline_n=7,
        )
        base.update(kw)
        return NightContext(**base)

    def test_observe_state_blocks_plan(self):
        p = build_plan(self._night(baseline_n=3))
        self.assertFalse(p.give_light)
        self.assertEqual(p.state, "S0")
        self.assertEqual(p.mode, "observe")

    def test_three_reference_used_when_given(self):
        n = self._night(d1=1.0, d2=0.0, d3=0.0)
        want, why = target_shift(n)
        self.assertAlmostEqual(want, -DEFAULT_CONFIG.planner.w_fluct)
        self.assertIn("三参照", why)

    def test_quality_d_freezes(self):
        p = build_plan(self._night(quality_grade="D"))
        self.assertFalse(p.give_light)
        self.assertEqual(p.state, "S3")

    def test_version_reference_not_used_without_d(self):
        n = self._night()
        want, why = target_shift(n)
        self.assertAlmostEqual(want, -0.5)
        self.assertNotIn("三参照", why)


if __name__ == "__main__":
    unittest.main()
