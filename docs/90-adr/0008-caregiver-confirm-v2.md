# ADR-0008 照护者确认层：两次确认替代反馈层（v2 结构）

- 状态：提案（**文档先行**；代码迁移在后续 PR 完成）
- 日期：2026-12-15
- 影响层：sensing / decision / execution / caregiver（原 feedback）
- 取代：ADR-0001 中「feedback 层」的命名与职责；ADR-0007 的 D7-3（归因入档）与 D7-5（事件反拉黑）

## 背景

原反馈层有四类记录（事件档案、依从性、相移代理、照护者反馈计数）加一套归因
（device / protocol / person / caregiver）。落地时发现它与照护者的真实使用方式不匹配：

- 归因需要证据链与人工复核，居家场景里多数事件**无法定性**；
- 归因一旦错了会触发错误动作（修设备、拉黑时段）；
- 照护者实际能提供的只有两件事：**今天这个方案执行吗**、**今天这些数据算进基线吗**。

同时，有效性门与基线原本放在决策层，但它们吃的是感知层的数据、产出的是相位量；
`offset` 一度来自命令行参数而非计算。

## 决定

### D1 删除归因与反馈层四类记录

删除 `Event`（含 `attributed_to`）、`Adherence` + `adherence_response`、
`PhaseProxy`、`CaregiverFeedback`（拒绝计数）。反馈层整体改为照护者确认层。

### D2 新增照护者确认层，只有两个契约

```python
NormalityHint(date, stream, metric, z, suggestion)                 # 常态性门给照护者的提示
PlanConfirmation(date, accepted, reason=None, confirmed_at=None)   # 今日方案确认
BaselineChoice(date, weights={"sleep": 1.0, "thermal": 1.0, "activity": 1.0})
```

`BaselineChoice.weights` 每位取 **1.0（纳入）/ 0.5（降权，默认 `weight_down`）/ 0.0（不纳入）**；
默认全 1.0，不操作时与 v1 一致。两者互相独立：不执行 ≠ 不入基线；不入基线 ≠ 不给光。

UI 侧的反向输入只剩这两项确认：原「患者状态 / 用药变化 / 手动给光」三组输入全部删除
（`docs/50-ui/README.md` 已同步改写；如需照明控制，另作独立功能）。

### D3 个人基线迁入感知层

`Baseline` 随有效性门迁至 `sensing/`；感知层输出 `SensingOutput`：
`cbtmin_clock / sigma_h / family / offset_h / baseline_median / baseline_band /
baseline_n / quality / rejected`。`offset = wrap(φ − baseline_median)`。

### D4 有效性门迁入感知层；常态性门留在决策层，只提示

- 有效性门删「物理不可能」：量程越界、设备故障、脱戴、相邻样本尖峰跳变；
- 常态性门判「不像他平时」，只出提示 `NormalityHint`（stream / metric / z / 建议），不删数据；
- UI 始终显示「当日基线」（中位数 ± 四分位带）+ 常态性提示，照护者对每一项三选一
  （纳入 1.0 / 降权 0.5 / 不纳入 0.0），写入 `BaselineChoice.weights`；
- 感知层的 `Baseline` 用**加权**中位数与加权四分位；权重 0 的数据保留但不进基线。

### D5 目标相移改为三参照加权

| 参照 | 含义 |
|---|---|
| `B_s` | 今日基线（按照护者勾选、含昨夜） |
| `B_l` | 至少 7 夜的平均基线 |
| `T` | 目标基线 `target_cbtmin_clock` |

```
d1 = φ − B_s     今日波动：多半是噪声，不追
d2 = B_s − B_l   短期漂移：可能真实，先重估基线
d3 = B_l − T     长期差距：治疗要处理
d1 + d2 + d3 = φ − T

Δ_target = clamp( −(0.15·d1 + 0.30·d2 + 0.55·d3), ±cap )
```

权重之和为 1：三段同向时结果等于总差距（再被 cap 截断），权重只在符号不一致时起作用。

### D6 状态机收敛为四状态判定

判定接在 decision 层入口（组装参照之后、三参照加权之前），输出 `state + cap`：

| 状态 | 名称 | 判据 | decision 动作 | cap |
|---|---|---|---|---|
| **S0** | 观察 | 无有效夜，或 `baseline_n < 7` | 不出方案，只记录 | — |
| **S1** | 正常 | 非 S0/S3，且 `σ_SE ≤ 1.0`（**新值**）、`\|d2\| ≤ 1 SE` | 出方案（可纠正） | 0.5 |
| **S2** | 维持 | `σ_SE > 1.0` 或 `\|d2\| > 1 SE`（且未到 S3） | 出维持方案 | 0.25 |
| **S3** | 冻结 | `σ_tau ≥ 3` 或 `quality == D` | 不出方案，转人工 | — |

优先级：`S3 冻结 > S0 观察 > S2 维持 > S1 正常`；S0 / S3 在入口直接返回，不再进目标相移与候选枚举。
旧 S4（夜间守护）移出（时刻不是状态）；S5（用药暂停）/ S7（临床联锁）依赖事件，v2 删除。
弃权不是状态（它是 cost 比较后的结果）。

**关于 1.0 这个新阈值**：`σ_SE = σ_rand / √n`（随机项标准误，**不含 b̂**）；阈值 1.0 h =
2 × `max_shift_per_day`（0.5）。**不能**把 1.0 用于含 b̂ 的 `σ_tau`：`b̂ ≥ 1.0`（stable = 1.0）⇒
`σ_tau > 1.0` 恒成立、S1 永不可达——这是 2026-12-10 记录过的互锁（当时把 `bias_robust_width`
从 1.0 改为 1.2 才解开）。`bias_robust_width = 1.2` 保留用于偏倚稳健性；S3 的 3.0 仍用总 `σ_tau`。

### D7 执行层增加照护者确认门

```
Plan ──► to_command ──► LightCommand ──► PlanConfirmation.accepted ──► executed / deferred / nothing
```

`plan.give_light=False` 时不问照护者（直接 `nothing`）；`deferred` 时保留 `command` 作记录、不亮灯。

### D8 删除夜间门控

`night_gate` / `NightInput` / `NightDecision` / `revoke_on_sleep_sign` 删除：零调用、
输入（床垫体动 / 腕表体动 / 照护者实时确认）无数据源、无时间戳（“±10 min 同向”结构上无法实现）、
10 lx 非疗效（Brown 2022 的夜间暴露限制只是避免干扰睡眠）。对应测试一并删除；
v2 不再提供夜间照明。

### D9 execution 删除 L2 / L3

`DayContext`、`DayBudget`、`PrescriptionWindow`、`window_from_plan`、`same_lobe`、`to_segments`、
`LiveState`、`SegmentDecision`、`segment_gate`、`to_night_input`、`night_segments`、`LightSegment`
全部删除。理由：L2 的输入（当日状态录入）已随 UI 简化删除；L3 的输入（体动设备）未接入。

v2 的 execution 只剩 `to_command` + `LightCommand` + `SPECTRUMS` + 照护者确认门 `execute()`。
代价：失去当日平移、剂量减档、分段与冷却、实时门控。

## 理由

- 照护者系统只需要**确认**，不需要**记录与解释**；砍掉归因让界面与契约都收敛为两个字段。
- 基线归感知层，`offset` 由“基线在手”的人算，决策层只剩“定目标、出方案”。
- 三参照加权把“该不该治”拆成三段：今日波动不追、短期漂移先重估基线、长期差距才追。
- 状态机不再需要历史事件输入，因此退化为无记忆的模式分类。

## 代价

- 失去事件档案：历史申诉与审计能力下降；日落综合征等事件只剩“照护者勾选不进基线”。
- 基线纳入完全依赖人工勾选：漏勾 / 误勾会直接改变基线，且没有自动兜底。
- 原 S5（用药暂停）/ S7（临床联锁）失去事件驱动的自动触发；临床禁忌只能靠“不执行 + 自由文本”。
- 权重 0.15 / 0.30 / 0.55 是提案值，尚无数据支撑。
- 无迟滞：若需要“进入冻结后需连续正常才解除”，必须额外保留 `previous_state`。
- 夜间不再提供任何照明：若将来需要夜间安抚光，应作为独立的安全功能重新设计（需设备接入与证据）。

## 验证 / 待办

- 权重敏感性扫描（**必须按 `|φ − T|` 分层**：大偏移被 cap 截断，权重只在轻度偏移上显差异）
- `Baseline` 圆周中位数（相位跨午夜时普通中位数会算错）
- 迁移回归：`BaselineChoice` 默认全选时，行为应与 v1 一致

## 实施拆分

| PR | 内容 | 层 |
|---|---|---|
| P1 | `caregiver/confirm.py`（两个 dataclass + 输入校验），不接线 | caregiver |
| P2 | `decision` / `execution` 接入 `proceed` 与 `baseline_flags`；删除归因依赖 | decision + execution |
| P3 | 删除 `feedback/`；UI 首页改为确认页；文档与测试同步 | ui + docs |

## 备注

- 本 ADR 合并后，README 与 `docs/20-layers/**` 描述的是 v2 目标结构；当前 `main` 的代码仍是 v1。
- ADR-0007 的其余决定（D1–D6、D8、D9）继续有效。
- **参数取值已确认**：新参数 `w=0.15/0.30/0.55`、`observe_min_nights=7`、`drift_threshold_se=1.0`、
  `weight_down=0.5`、清洗阈值按方案；**维持触发用新值 `maintenance_sigma_se=1.0`（作用在随机项 SE，不含 b̂）**；
  其余沿用：单日上限 0.5、维持上限 0.25、冻结 `SAFE_SIGMA_H=3.0`、弃权 `ambiguity_margin=0.05`、
  `bias_robust_width=1.2`（保留用于偏倚稳健性，不再作维持阈值）。
