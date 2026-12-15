"""v2 感知层迁移的单元测试：有效性门、加权基线、SensingOutput。

对应 ADR-0008 / v2 迁移清单 P1。
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adlight.sensing.baseline import Baseline  # noqa: E402
from adlight.sensing.output import SensingOutput  # noqa: E402
from adlight.sensing.validity import GateDecision, validity_gate  # noqa: E402


class TestValidityGate(unittest.TestCase):
    def test_impossible_value_is_deleted_with_reason(self):
        r = validity_gate(missing_rate=0.0, artifact_rate=0.0, impossible_value=True)
        self.assertEqual(r.decision, GateDecision.DELETE)
        self.assertEqual(r.reason_code, "impossible")

    def test_high_artifact_is_deleted(self):
        r = validity_gate(missing_rate=0.0, artifact_rate=0.5)
        self.assertEqual(r.decision, GateDecision.DELETE)
        self.assertEqual(r.reason_code, "fault")

    def test_high_missing_is_not_worn(self):
        r = validity_gate(missing_rate=0.9, artifact_rate=0.0)
        self.assertEqual(r.decision, GateDecision.DELETE)
        self.assertEqual(r.reason_code, "not_worn")

    def test_mid_missing_is_flagged_not_deleted(self):
        r = validity_gate(missing_rate=0.5, artifact_rate=0.0)
        self.assertEqual(r.decision, GateDecision.FLAG)

    def test_clean_is_accepted(self):
        r = validity_gate(missing_rate=0.1, artifact_rate=0.1)
        self.assertEqual(r.decision, GateDecision.ACCEPT)

    def test_compat_reexport(self):
        from adlight.decision.gates import GateDecision as G2, Baseline as B2, validity_gate as v2

        self.assertIs(G2, GateDecision)
        self.assertIs(B2, Baseline)
        self.assertIs(v2, validity_gate)


class TestWeightedBaseline(unittest.TestCase):
    def test_equal_weights_match_v1(self):
        b = Baseline()
        for d, v in enumerate([5.0, 5.1, 5.2, 5.3, 5.4]):
            b.add(d, v)
        self.assertAlmostEqual(b.point(), 5.2, places=6)
        self.assertEqual(b.window, 8)
        self.assertIsNotNone(b.band())

    def test_zero_weight_excluded_from_stats(self):
        b = Baseline()
        for d, v in enumerate([1.0, 2.0, 3.0, 4.0, 5.0]):
            b.add(d, v)
        b.add(5, 100.0, weight=0.0)
        self.assertAlmostEqual(b.point(), 3.0, places=6)
        # 有效样本仍是 5 个 → 有带；若把权重 0 算进去会被 100 拉走
        band = b.band()
        self.assertIsNotNone(band)
        self.assertLess(band[1], 10.0)

    def test_zero_weight_not_counted_for_min_band(self):
        b = Baseline()
        for d, v in enumerate([1.0, 2.0, 3.0, 4.0]):
            b.add(d, v)
        b.add(4, 5.0, weight=0.0)
        self.assertIsNone(b.band())  # 有效样本 4 < 5

    def test_downweight_pulls_toward_majority(self):
        b = Baseline()
        for d, v in enumerate([1.0, 2.0, 3.0, 4.0, 5.0]):
            b.add(d, v)
        b.add(5, 100.0, weight=0.5)
        p = b.point()
        self.assertIsNotNone(p)
        self.assertGreater(p, 3.0)
        self.assertLess(p, 4.0)

    def test_should_reset_uses_weighted_point(self):
        b = Baseline()
        for d, v in enumerate([5.0, 5.1, 5.2, 5.3, 5.4]):
            b.add(d, v)
        self.assertTrue(b.should_reset(7.0, 3.0, 0.5))
        self.assertFalse(b.should_reset(7.0, 2.9, 0.5))


class TestSensingOutput(unittest.TestCase):
    def test_defaults(self):
        out = SensingOutput(cbtmin_clock=3.5, sigma_h=0.82, family="fused")
        self.assertIsNone(out.offset_h)
        self.assertIsNone(out.baseline_median)
        self.assertIsNone(out.baseline_band)
        self.assertEqual(out.baseline_n, 0)
        self.assertEqual(out.rejected, ())

    def test_fields(self):
        out = SensingOutput(
            cbtmin_clock=3.5,
            sigma_h=0.82,
            family="fused",
            offset_h=-0.25,
            baseline_median=3.75,
            baseline_band=(3.2, 4.3),
            baseline_n=7,
            rejected=({"day": 1, "reason": "fault"},),
        )
        self.assertEqual(out.offset_h, -0.25)
        self.assertEqual(out.baseline_n, 7)
        self.assertEqual(out.rejected[0]["reason"], "fault")


if __name__ == "__main__":
    unittest.main()
