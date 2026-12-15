"""交付前机械检查：相对链接、图片、⟨?⟩、代码块、关键数值断言。

用法：uv run python scripts/check_delivery.py
退出码 0 = 全部通过；1 = 有失败项（逐条打印）。
"""

from __future__ import annotations

import json
import math
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MD = [p for p in ROOT.rglob("*.md")
      if ".git" not in p.parts and ".venv" not in p.parts]
failures: list[str] = []

# 1 相对链接与图片引用
link_re = re.compile(r"!?\[[^\]]*\]\(([^)#]+)(?:#[^)]*)?\)")
for p in MD:
    text = p.read_text(encoding="utf-8")
    for target in link_re.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "data:")):
            continue
        if target.startswith("<") and target.endswith(">"):
            target = target[1:-1]
        resolved = (p.parent / target).resolve()
        if not resolved.exists() and not (ROOT / target).exists():
            failures.append(f"悬空链接 {p.relative_to(ROOT)} -> {target}")

# 2 未核对标记
for p in MD:
    if "⟨?⟩" in p.read_text(encoding="utf-8"):
        failures.append(f"⟨?⟩ 残留 {p.relative_to(ROOT)}")

# 3 代码块配对
for p in MD:
    n = p.read_text(encoding="utf-8").count("```")
    if n % 2:
        failures.append(f"代码块未闭合 {p.relative_to(ROOT)}")

# 4 数据契约与数值断言
plan_path = ROOT / "ui" / "sample_plan.json"
if not plan_path.exists():
    failures.append("缺少 ui/sample_plan.json")
else:
    pl = json.loads(plan_path.read_text(encoding="utf-8"))["plan"]
    m = re.search(r"实际目标\s*([+-]?\d+\.\d+)\s*h", pl.get("reason", ""))
    if pl.get("give_light") and pl.get("target_shift") is not None:
        if not m or abs(float(m.group(1)) - pl["target_shift"]) > 1e-9:
            failures.append("样例 reason 内目标与 target_shift 不一致")
    if pl.get("dose_kedi_h") is not None and pl["dose_kedi_h"] > 1.5:
        failures.append("样例剂量超过 max_executable_dose 1.5")

for rel in ("outputs/prc_sensitivity.csv", "outputs/error_budget_7x5.csv",
            "outputs/real_cards/02d20bbd.json", "outputs/real_cards/031b4af5.json",
            "outputs/real_cards/0b918943.json", "figures/fig6_prc_sensitivity.png"):
    if not (ROOT / rel).exists():
        failures.append(f"缺少交付产物 {rel}")

# 5 参数计数
sys.path.insert(0, str(ROOT / "src"))
import dataclasses  # noqa: E402
from adlight.config import DEFAULT_CONFIG  # noqa: E402
total = sum(len(dataclasses.fields(getattr(DEFAULT_CONFIG, f.name)))
            for f in dataclasses.fields(DEFAULT_CONFIG)
            if dataclasses.is_dataclass(getattr(DEFAULT_CONFIG, f.name)))
if total != 56:
    failures.append(f"config 参数总数 {total} ≠ 56（param-provenance.md 需同步）")

# 6 全仓「N 项测试」声明 = 实际收集数（机械守卫 a）
#    只核 README 会漏掉 docs/ 下的旧值（158 项曾残留三处），故扫全部 md。
collected = unittest.TestLoader().discover(
    start_dir=str(ROOT / "tests"), top_level_dir=str(ROOT / "tests")
).countTestCases()
readme = (ROOT / "README.md").read_text(encoding="utf-8")
declared: list[tuple[str, int]] = []
for p in MD:
    for x in re.findall(r"(\d+)\s*项测试", p.read_text(encoding="utf-8")):
        declared.append((str(p.relative_to(ROOT)), int(x)))
wrong = [(f, n) for f, n in declared if n != collected]
if wrong:
    failures.append(f"测试数声明与实收 {collected} 不符：{wrong}")
if not any(f == "README.md" for f, _ in declared):
    failures.append("README 缺少「N 项测试」声明")

# 7 禁用字符串与旧峰位叙事（机械守卫 b）：
#    纯字面串只留不会误伤正常语句的旧口径；带单位的旧峰位数字改正则，
#    仅在「峰位 / peak」语境下命中——裸的「5.0 h」常是正常语句，
#    用字面串会误伤（2026-12-10 修正）。大小写不敏感，单位兼容 h / 小时。
BANNED_LITERAL = [
    "1.296",          # 旧置信界常数，已由 √(−8·ln 0.9) 取代
    "134 项",         # 旧测试数表述
    "D/(D+3)",        # 旧剂量模型
    "D50=3",          # 旧 d50 值（现 1.0 kEDI·h）
    "相对睡眠中点",    # 旧 PRC 峰位坐标系
]
_NUM = r"(?:3\.7|5\.0|16\.2|17\.5)"
_UNIT = r"(?:\s*h\b|\s*小时)"
BANNED_PATTERNS = [
    re.compile(rf"(?:峰位|peak)[^\n]{{0,40}}?{_NUM}{_UNIT}", re.IGNORECASE),
    re.compile(rf"{_NUM}{_UNIT}[^\n]{{0,20}}(?:峰位|peak)", re.IGNORECASE),
]
for p in MD:
    for lineno, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        for bad in BANNED_LITERAL:
            if bad in line:
                failures.append(f"禁用字符串「{bad}」{p.relative_to(ROOT)}:{lineno}")
        for pat in BANNED_PATTERNS:
            if pat.search(line):
                failures.append(f"旧峰位叙事 {p.relative_to(ROOT)}:{lineno}（{pat.pattern}）")

# 8 real_stratify.csv 表头契约（机械守卫 c）
strat_csv = ROOT / "outputs" / "real_stratify.csv"
if strat_csv.exists():
    header = strat_csv.read_text(encoding="utf-8").splitlines()[0]
    cols = [c.strip() for c in header.split(",")]
    if "direction_spread_h" not in cols:
        failures.append("outputs/real_stratify.csv 表头缺少 direction_spread_h")
    if "direction_se_h" in cols:
        failures.append("outputs/real_stratify.csv 表头残留旧列 direction_se_h")

# 9 README 偏倚数字复算（机械守卫 d）：
#    只核 README：按交付约定这三个数只写在 README 的偏倚段；§6 的「全仓」
#    只针对「N 项测试」声明，两者范围不同，不要合并。
#    loss(e) = 1 − exp(−e²/8)，e² = b² + σ²/n；10% 损失线 e_max = √(−8·ln 0.9)。
#    3 夜达标上限 b ≤ √(e_max² − σ²/3)，两个 σ 直接读 config，不硬编码。
#    不只查「数字出现过」，还查数字出现在对应锚/损失线的语境里：否则把行为锚的
#    0.377 错写到温度锚那句也能过（2026-12-10 二次审查补）。
e_max = math.sqrt(-8.0 * math.log(0.9))
b_behavioral = math.sqrt(e_max**2 - DEFAULT_CONFIG.anchor.sigma_behavioral**2 / 3.0)
b_thermal = math.sqrt(e_max**2 - DEFAULT_CONFIG.anchor.sigma_thermal**2 / 3.0)
for token, anchor in ((f"{e_max:.3f}", "10% 损失线"),
                      (f"{b_behavioral:.3f}", "行为锚"),
                      (f"{b_thermal:.3f}", "温度锚")):
    if not re.search(rf"(?<!\d){re.escape(token)}(?!\d)", readme):
        failures.append(f"README 缺少复算值 {token}")
    elif not re.search(rf"{re.escape(anchor)}[\s\S]{{0,120}}?{re.escape(token)}(?!\d)", readme):
        failures.append(f"README 中 {token} 未与「{anchor}」同现（数字对但语境错）")
if '因此"≥7 夜才能定型"' in readme:
    failures.append('README 仍用「因此」把 10% 损失线与夜数判据串成因果')

# 10 CI action SHA（机械守卫 e）：首轮审查的致命问题是 setup-uv 的 pin
#    指向 GitHub 上不存在的 commit。禁止旧 SHA 回流，并要求两处 pin 都是
#    40 位完整 SHA（浮动 @v5 或截断 SHA 都不收）。真实存在性仍需联网核对。
ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
if "3e86134580f53b6e7d3e5825e6df44a56d58e1f6" in ci_yml:
    failures.append("ci.yml 回流了不存在的 setup-uv SHA 3e861345...")
pins = re.findall(r"uses:\s+[\w./-]+@([0-9a-fA-F]+)\b", ci_yml)
if not pins:
    failures.append("ci.yml 未找到 SHA pin 的 action")
for pin in pins:
    if len(pin) != 40:
        failures.append(f"ci.yml action pin 不是 40 位完整 SHA：{pin}")

if failures:
    print("FAIL")
    for f in failures:
        print(" -", f)
    raise SystemExit(1)
print(f"PASS：{len(MD)} 个 markdown、链接/图片/⟨?⟩/代码块、样例自检、"
      f"参数计数 56、全仓测试数声明 {collected}、禁用串/旧峰位正则、"
      "real_stratify 表头与 README 偏倚数字（含语境）复算全通过")
