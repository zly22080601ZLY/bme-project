"""v2 照护者确认层与执行确认门的单元测试（ADR-0008 / P3）。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adlight.caregiver import (  # noqa: E402
    STREAMS,
    BaselineChoice,
    NormalityHint,
    PlanConfirmation,
)
from adlight.decision.planner import Plan  # noqa: E402
from adlight.execution.light import execute  # noqa: E402


def giving_plan() -> Plan:
    return Plan(
        date="2026-12-15",
        give_light=True,
        reason="test",
        duration_min=30,
        illuminance_kedi=2.0,
    )


class TestCaregiverContracts(unittest.TestCase):
    def test_baseline_choice_default_all_included(self):
        c = BaselineChoice(date="2026-12-15")
        self.assertEqual(set(c.weights), set(STREAMS))
        self.assertTrue(all(w == 1.0 for w in c.weights.values()))

    def test_baseline_choice_accepts_three_levels(self):
        c = BaselineChoice(date="2026-12-15", weights={"sleep": 0.5, "thermal": 0.0, "activity": 1.0})
        self.assertEqual(c.weight_for("sleep"), 0.5)
        self.assertEqual(c.weight_for("thermal"), 0.0)
        self.assertEqual(c.weight_for("activity"), 1.0)

    def test_baseline_choice_rejects_out_of_range(self):
        with self.assertRaises(ValueError):
            BaselineChoice(date="2026-12-15", weights={"sleep": 1.5})
        with self.assertRaises(ValueError):
            BaselineChoice(date="2026-12-15", weights={"sleep": -0.1})

    def test_plan_confirmation_fields(self):
        c = PlanConfirmation(date="2026-12-15", accepted=False, reason="今天要出门")
        self.assertFalse(c.accepted)
        self.assertEqual(c.reason, "今天要出门")

    def test_normality_hint(self):
        h = NormalityHint(date="2026-12-15", stream="sleep", metric="SE", z=2.1, suggestion="exclude")
        self.assertEqual(h.z, 2.1)
        self.assertEqual(h.suggestion, "exclude")

    def test_confirmations_are_independent(self):
        # 不执行 ≠ 不入基线；不入基线 ≠ 不给光：两个对象之间没有联动字段
        pc = PlanConfirmation(date="2026-12-15", accepted=False)
        bc = BaselineChoice(date="2026-12-15", weights={"sleep": 1.0})
        self.assertFalse(pc.accepted)
        self.assertEqual(bc.weight_for("sleep"), 1.0)


class TestExecuteGate(unittest.TestCase):
    def test_accepted_gives_executed(self):
        pc = PlanConfirmation(date="2026-12-15", accepted=True)
        r = execute(giving_plan(), pc, start_clock="07:00")
        self.assertEqual(r.status, "executed")
        self.assertIsNotNone(r.command)

    def test_declined_gives_deferred_with_record(self):
        pc = PlanConfirmation(date="2026-12-15", accepted=False, reason="外出")
        r = execute(giving_plan(), pc, start_clock="07:00")
        self.assertEqual(r.status, "deferred")
        self.assertIsNotNone(r.command)
        self.assertEqual(r.reason, "外出")

    def test_no_light_never_asks_caregiver(self):
        plan = Plan(date="2026-12-15", give_light=False, reason="今日不给光")
        pc = PlanConfirmation(date="2026-12-15", accepted=False)
        r = execute(plan, pc, start_clock="07:00")
        self.assertEqual(r.status, "nothing")
        self.assertIsNone(r.command)
        self.assertEqual(r.reason, "今日不给光")


if __name__ == "__main__":
    unittest.main()
