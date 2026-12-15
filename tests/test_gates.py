"""gates：降级契约与基线重置判据的单元测试。

降级阈值契约（2026-12-10 二次修复，与 planner.bias_robust_width=1.2 同源同边界）：

    σ_tau ≥ 3.0 h          → safe（factor 0.0，冻结处方）
    1.2 h < σ_tau < 3.0 h  → reduced（factor 0.5，维持档：上限压到 0.25 h）
    σ_tau ≤ 1.2 h          → normal（factor 1.0，纠正档可达）

σ_tau 由调用方按 sqrt(b̂² + (σ_rand/√n)²) 算好后传入；missing_rate 只进
note 文案、不触发。恰等于 1.2 h 不降档（planner 用 `>`，两处必须一致）。
"""

from __future__ import annotations

import dataclasses
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from adlight.config import DEFAULT_CONFIG  # noqa: E402
from adlight.decision.gates import Baseline, degrade  # noqa: E402

STABLE_BIAS = 1.0  # confidence.bias_upper_by_phenotype["stable"]
SIGMA_RAND = 1.45  # anchor.sigma_behavioral 量级


class TestDegrade(unittest.TestCase):
    def test_sigma_at_least_3_is_safe(self):
        d = degrade(missing_rate=0.0, tau_sigma=3.0)
        self.assertEqual(d.level, "safe")
        self.assertEqual(d.factor, 0.0)

    def test_sigma_between_1_2_and_3_is_reduced(self):
        d = degrade(missing_rate=0.0, tau_sigma=1.5)
        self.assertEqual(d.level, "reduced")
        self.assertEqual(d.factor, 0.5)
        self.assertIn("维持档：上限压到 0.25 h", d.note)

    def test_sigma_below_1_2_is_normal(self):
        d = degrade(missing_rate=0.0, tau_sigma=1.0)
        self.assertEqual(d.level, "normal")
        self.assertEqual(d.factor, 1.0)

    def test_boundary_at_1_2_is_normal(self):
        # 恰等于 bias_robust_width 不降档：planner.build_plan 用 `>`，
        # 旧实现用 `>=`，σ_tau=1.2 h 时 UI 显示维持档却按纠正档出处方。
        d = degrade(missing_rate=0.0, tau_sigma=1.2)
        self.assertEqual(d.level, "normal")
        self.assertEqual(d.factor, 1.0)

    def test_just_above_1_2_is_reduced(self):
        d = degrade(missing_rate=0.0, tau_sigma=1.2001)
        self.assertEqual(d.level, "reduced")
        self.assertEqual(d.factor, 0.5)

    def test_missing_rate_0_9_does_not_trigger_safe(self):
        # 缺失率只进 note 文案，不参与触发（ADR-0004）
        d = degrade(missing_rate=0.9, tau_sigma=1.0)
        self.assertEqual(d.level, "normal")
        self.assertNotEqual(d.level, "safe")
        self.assertIn("缺失率 90%", d.note)

    def test_tau_sigma_argument_is_live(self):
        # 死参数回归守卫：旧实现忽略传入的 tau_sigma、在函数内另算一遍，
        # 传 99.0 仍可能返回 normal。
        d = degrade(missing_rate=0.18, tau_sigma=99.0)
        self.assertEqual(d.level, "safe")

    def test_threshold_follows_config(self):
        # 阈值必须读 cfg.planner.bias_robust_width，不写死 1.2。
        cfg = dataclasses.replace(
            DEFAULT_CONFIG,
            planner=dataclasses.replace(DEFAULT_CONFIG.planner, bias_robust_width=0.5),
        )
        self.assertEqual(degrade(missing_rate=0.0, tau_sigma=0.5, cfg=cfg).level, "normal")
        self.assertEqual(degrade(missing_rate=0.0, tau_sigma=0.6, cfg=cfg).level, "reduced")

    def test_stable_many_nights_reaches_normal(self):
        # stable b̂=1.0，σ_rand/√n → 0 ⇒ σ_tau → 1.0 < 1.2 → normal；
        # 旧阈值 1.0 与 σ_tau ≥ b̂ ≥ 1.0 互锁，normal 档对所有分型不可达。
        sigma = (STABLE_BIAS**2 + (SIGMA_RAND / 1_000_000**0.5) ** 2) ** 0.5
        d = degrade(missing_rate=0.0, tau_sigma=sigma)
        self.assertEqual(d.level, "normal")
        self.assertEqual(d.factor, 1.0)


class TestDegradeWiring(unittest.TestCase):
    """调用方链路：degrade / modes / build_plan 必须共用量化后的 σ_tau 与同一 cfg。

    旧缺口：cli.assemble 与 plan_real.build_card 只把 round(τ,3) 交给
    NightContext，degrade 用未舍入值 → (1.2, 1.2005) 区间同一张卡出现
    「维持档 0.25 h」与「纠正档 0.5 h」。
    """

    def test_assemble_level_and_mode_agree_across_bias(self):
        from adlight.cli import assemble

        for b in (1.0, 1.05, 1.06, 1.065, 1.07, 1.08, 1.1, 1.2):
            for thermal in (False, True):
                p = assemble(bias=b, use_thermal=thermal, nights=7, cfg=DEFAULT_CONFIG)
                pl = p["plan"]
                with self.subTest(b=b, thermal=thermal):
                    if pl["give_light"]:
                        self.assertEqual(
                            p["degradation"]["level"] == "reduced",
                            pl["mode"] == "maintenance",
                            f"b={b} thermal={thermal}: "
                            f"level={p['degradation']['level']} mode={pl['mode']}",
                        )
                    else:
                        # 弃权路径：target_shift=0，planner 按「今日不给光」返回
                        # maintenance，与 τ 档位无关，不能拿它判一致性。
                        self.assertEqual(pl["target_shift"], 0.0)
                        self.assertEqual(pl["mode"], "maintenance")

    def test_quantized_sigma_keeps_level_and_mode_aligned(self):
        from adlight.decision.planner import NightContext, build_plan

        for s in (1.2, 1.2001, 1.2005, 1.201, 1.25):
            q = round(s, 3)
            d = degrade(missing_rate=0.18, tau_sigma=q, cfg=DEFAULT_CONFIG)
            n = NightContext(cbtmin=5.9, sleep_end=8.0, tau_sigma=q, offset=1.2,
                             phenotype="stable", degradation=d.level)
            mode = build_plan(n, DEFAULT_CONFIG).mode
            with self.subTest(s=s):
                self.assertEqual(d.level == "reduced", mode == "maintenance")

    def test_custom_cfg_reaches_degrade_through_assemble(self):
        from adlight.cli import assemble

        # 自定义 width=1.3 时 σ_tau≈1.229 应两边都是 normal；若 degrade 没收到
        # cfg（仍用默认 1.2），它会判 reduced，与 planner 相反。
        cfg = dataclasses.replace(
            DEFAULT_CONFIG,
            planner=dataclasses.replace(DEFAULT_CONFIG.planner, bias_robust_width=1.3),
        )
        p = assemble(bias=1.1, use_thermal=False, nights=7, cfg=cfg)
        self.assertEqual(p["degradation"]["level"], "normal")
        self.assertEqual(p["plan"]["mode"], "normal")


class TestShouldReset(unittest.TestCase):
    def test_two_conditions_both_required(self):
        b = Baseline()
        for day, value in enumerate([5.0, 5.1, 5.2, 5.3, 5.4]):
            b.add(day, value)
        # 变点显著 + 偏离 ≥ 2 SD → 重置
        self.assertTrue(b.should_reset(7.0, 3.0, 0.5))
        # 变点不显著（即使偏离大）→ 不重置
        self.assertFalse(b.should_reset(7.0, 2.9, 0.5))
        # 偏离不足 2 SD（即使变点显著）→ 不重置
        self.assertFalse(b.should_reset(5.5, 3.0, 0.5))

    def test_deviation_boundary_is_inclusive(self):
        b = Baseline()
        for day, value in enumerate([5.0, 5.1, 5.2, 5.3, 5.4]):
            b.add(day, value)
        # 恰好 2 SD 即触发（|6.2 − 5.2| = 1.0 = 2 × 0.5）
        self.assertTrue(b.should_reset(6.2, 3.0, 0.5))


if __name__ == "__main__":
    unittest.main()
