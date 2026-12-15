# bme-pro · adlight

面向阿尔茨海默病（AD）居家患者的**准闭环自适应光疗系统**。BME1101 项目仓库。

- **被控对象**：昼夜节律
- **控制量**：光的时点 / 照度 / 光谱 / 时长
- **反馈量**：居家可测的相位（行为族 + 温度族锚点）
- **本期闭环位置**：决策层内部（光 → 相移的实测闭环属下一阶段）

本阶段产出是**可实现、可评审的决策规格**，不是临床疗效结论。

```
感知 sensing ──▶ 决策 decision ──▶ 照护者确认 caregiver ──▶ 执行 execution
  两族锚点/融合      三参照权重/分型/PRC/反解      两次确认               光参数/照护者确认门
  有效性门/基线      常态性门(只提示)/模式判定  今日方案 / 基线纳入      （L2/L3 与夜间门控 v2 删除）
```

> **结构 v2（ADR-0008，文档先行）**：原「反馈层」改为「照护者确认层」——照护者只做
> 两次确认：**今天这个方案执行吗**、**今天这些数据算进基线吗**（UI 显示当日基线，常态性门
> 标出可疑项，每项可选 纳入 / 降权 / 不纳入）。归因、事件档案、
> 依从性、相移代理与拒绝计数全部删除。有效性门与个人基线迁入感知层；目标相移改为
> 「今日基线 / ≥7 夜基线 / 目标」三参照加权；状态机收敛为四状态判定（S0 观察 / S1 正常 / S2 维持 / S3 冻结）；执行层在给光前
> 多一道照护者确认门。**代码迁移在后续 PR 完成**，见 [`docs/90-adr/0008-caregiver-confirm-v2.md`](docs/90-adr/0008-caregiver-confirm-v2.md)。

## 目录地图

| 路径 | 层 | 作用 |
|---|---|---|
| `src/adlight/sensing/` | 感知 | 锚点、双点皮温、cosinor/EKF、质量分级、数据读取、**有效性门、基线/offset（v2）** |
| `src/adlight/decision/` | 决策 | 常态性门（只提示）、分型、PRC、三参照加权、给光点反解、模式判定 |
| `src/adlight/execution/` | 执行 | 光参数、**照护者确认门（v2）**（L2/L3 与夜间门控 v2 删除） |
| `src/adlight/caregiver/` → 当前 `feedback/` | 照护者确认 | **v2 目标**：今日方案确认 + 基线纳入确认（仅两次确认；归因/事件/依从性删除） |
| `src/adlight/validation/` | 验证 | 指标、分层报告、误差预算、合成数据 |
| `src/adlight/config.py` | — | **全部参数唯一真相源**（LIT / SET / CONS 三类来源） |
| `ui/` | — | 照护者终端原型（零依赖，双击 `index.html`） |
| `docs/` | — | 按报告章节 + 按层的双向索引，见 [`docs/index.md`](docs/index.md) |
| `scripts/` | — | 入口：仿真、缺失率扫描、UI 导出、PRC 出图 |

文档与报告章节的对应表在 [`docs/index.md`](docs/index.md)；架构决策记录在
[`docs/90-adr/`](docs/90-adr/README.md)。

## 快速开始

```bash
uv sync                                               # 首次：按 .python-version + uv.lock 建环境
uv run python -m adlight.cli plan --demo               # 生成次日方案（合成数据）
uv run python -m adlight.cli plan --demo --no-thermal  # 对照：只用行为锚
uv run python scripts/export_ui.py --tendency early --scenario delayed         # 刷新总站样本 ui/sample_plan.*
uv run python scripts/export_ui.py --target demo --tendency early --scenario delayed  # 刷新控制面板 ui/demo/today/plan.*
uv run python -m unittest discover -s tests -t tests   # 243 项测试
```

Mac / Windows 统一用 uv，详见 [`docs/dev-env.md`](docs/dev-env.md)。

## 一次决策长什么样

```
CBTmin    03:30  σ = 0.82 h  (fused)
  行为锚  04:27  睡眠中点 2.22 h + (时长/2 − 2) = +2.23 h
  温度锚  03:40  DPG 峰 4.17 h + Δ1 1.50 h
  温度锚  03:30  DPG 晨降 6.50 h - Δ2 1.00 h
今日给光  07:15 – 07:45（中点 07:30）
  剂量    0.38 kEDI·h，30 min，0.8 kEDI
  预测    Δφ̂ = -0.25 h（目标 -0.25 h）
```

示例由 `uv run python -m adlight.cli plan --demo --tendency early` 生成；
`--tendency` 是干预前固有倾向，须由病史给出，不能用当次估计反推。

注意行为锚与温度锚差约 1 h——这不是程序错误，而是两族的偏倚不同。
两族差超过 1.5 h 时系统会判不一致并降权（`sensing.anchors.fuse`）。

## 这个系统的可信度在哪里

一句话：**随机误差可信，系统偏倚不可信；而处方正确性由偏倚决定。**

```
e(n) = sqrt(b² + σ²/n)        n → ∞ 时 e → b
```

- 10% 损失线是 e = √(b² + σ²/n) ≤ 0.918 h（= √(−8·ln 0.9)）；3 夜时行为锚
  （σ = 1.45）要求 b ≤ 0.377 h，温度锚（σ = 0.6）要求 b ≤ 0.850 h
- 偏倚超过 0.918 h 时**任何夜数都达不到 10%**
- 另一条判据「随机项贡献 ≤ 5%」给出 n* = 9σ²/b²（σ = 1.45 时 b = 1.5 h → 8.4 夜、
  b = 2.0 h → 4.7 夜）；它和 10% 损失线不是同一条，不能互相推。b 未知时，
  任何"需要多少夜"的规定都是拍脑袋

完整的 7×5 误差表和推导见 [`docs/30-validation/bias-vs-noise.md`](docs/30-validation/bias-vs-noise.md)。
系统对这件事的处理方式不是"装作没有"，而是：

- `build_plan` 弃权接线：以可行偏倚区间 [−b̂, +b̂] 检查真实 τ 是否落入禁光区 /
  无治疗窗 / 反向叶，落则弃权
- `planner.bias_sensitivity` 本身仍是展示面板（在 b ∈ [−3, +3] h 上扫一遍），
  配合 UI 的"偏倚敏感性"条把这份处方对未标定偏倚的依赖直接摆出来，不参与决策
- `validation/indicators.stratify`：按分型分层报指标，避免总体中位数稀释早醒型的失败

## 两条实现线（别混）

| 模块 | 用途 | 状态 |
|---|---|---|
| `decision/prc.py` | 正弦两叶工程占位 + S0–S9 状态机 | 遗留工程占位，已不服务任何脚本，保留为历史对照 |
| `decision/prc_model.py` | 双高斯 + 剂量饱和，以 CBTmin 为原点 | 给光点反解用，见 ADR-0002 |

`decision/planner.py` 只依赖后者。

## 数据

原始数据不入库；伪名派生汇总按 outputs 纪律入库（见 [`outputs/README.md`](outputs/README.md)）。
仓库只含读取器与数据字典：
[`data/README.md`](data/README.md)、[`data/dictionary/`](data/dictionary/README.md)。

## 协作

- 第一次用本仓库的成员，先看 [`CONTRIBUTING.md`](CONTRIBUTING.md)（怎么 clone、怎么开分支、怎么提 PR）
- `main` 保护，改动走 PR；各目录 owner（谁改哪）见 [`docs/00-report/team.md`](docs/00-report/team.md)，审批人是 `.github/CODEOWNERS` 里的组长
- 一个 PR 只动一个层
- 参数只改 `config.py`，并注明来源（LIT / SET / CONS）
- 改行为必须同时改对应层文档

## 不做什么

- 不评价光疗临床疗效
- 不替代实验室 DLMO 作为金标准
- 不自研硬件（双点皮温、眼位剂量计为接入方向）
- 不涉及中重度痴呆照护流程改造

## 已知缺口

1. PRC 参数（峰位取 Khalsa 2003 原文值；幅值折减、半饱和剂量为设定值）无外部标定
2. 行为锚与生理相位的偏倚未标定；温度锚的 Δ1/Δ2 待试点标定
3. 温度链路只有合成数据验证，无真实皮温记录
4. ICNIRP 限值的逐波长计算未实现
5. 原始信号链、眼位剂量计未接入

上述各项只提高观测质量、不改变决策架构。
