"""执行层（v2）：to_command 与照护者确认门的单元测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adlight.decision.planner import Plan  # noqa: E402
from adlight.execution import light  # noqa: E402


def make_plan(illuminance: float = 2.3, duration: int = 60, give: bool = True) -> Plan:
    return Plan(
        date="2026-12-15",
        give_light=give,
        reason="测试处方",
        duration_min=duration,
        illuminance_kedi=illuminance,
        dose=illuminance * duration / 60.0,
    )


class TestToCommand(unittest.TestCase):
    def test_gives_command(self):
        cmd = light.to_command(make_plan(), start_clock="07:00")
        self.assertIsNotNone(cmd)
        self.assertEqual(cmd.start_clock, "07:00")
        self.assertEqual(cmd.duration_min, 60)
        self.assertEqual(cmd.illuminance_kedi, 2.3)
        self.assertEqual(cmd.ramp_seconds, 60)
        self.assertEqual(cmd.auto_off_min, 65)

    def test_no_light_returns_none(self):
        self.assertIsNone(light.to_command(make_plan(give=False), start_clock="07:00"))

    def test_spectrum_phase(self):
        cmd = light.to_command(make_plan(), start_clock="07:00", phase="evening")
        self.assertTrue(any("琥珀" in s for s in light.SPECTRUMS.values()))
        self.assertIn("傍晚", cmd.spectrum)

    def test_describe(self):
        cmd = light.to_command(make_plan(), start_clock="07:00")
        self.assertIn("07:00", cmd.describe())
        self.assertIn("60 min", cmd.describe())


if __name__ == "__main__":
    unittest.main()
