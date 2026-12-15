# 执行层

> 对应中期汇报 3.7、3.9 节与 Issue #39。代码：`adlight.execution.light`

优先级 **安全 > 睡眠 > 光疗**。层内三件事：把方案翻成光参数、把住夜间这道门、
在处方窗口内按当日状态与实时状态「打折扣」。

> **v2 结构（ADR-0008，文档先行）**：顶层流程收敛为两步——先由 decision 的 Plan 算出
> 真正的光（`to_command`），再按照护者确认决定今天是否给光。L2/L3（当日适配 / 实时门控）
> 保留为窗口内的实现细节。

## 照护者确认门（v2）

```
Plan ──► to_command ──► LightCommand（几点、多久、多亮、光谱、爬坡、自动熄灭）
                             │
              PlanConfirmation.accepted ──► 执行 / 不执行
```

| `plan.give_light` | `accepted` | 结果 |
|---|---|---|
| True | True | `executed` —— 出光 |
| True | False | `deferred` —— 保留 command 作记录，不亮灯 |
| False | — | 不问照护者，直接 `nothing` |

照护者的拒绝只是自由文本原因，不分类、不归因。

## 三条硬规矩（写在代码里）

| 规矩 | 含义 | 落实位置 |
|---|---|---|
| **R1 方向唯一** | 不得改变处方方向，只允许延后 / 减量 / 取消 | `same_lobe()`：平移跨叶即 `refused` |
| **R2 预算封顶** | 单日累计 ≤ 处方剂量 × 1.2；夜间光单独记账 | `DayBudget.can_afford()`；`night_lx_min` |
| **R3 只降不升** | 照度、时长只能下调，上调必须回决策层重算 | `to_segments()` 减档后 `assert after ≤ before` |

破一条，本层就会变成第二个决策器。L3 只能在 L2 给出的窗口内动作，**不产生新窗口**。

## 处方 → 指令（L1，保留）

```python
from adlight.execution import light

cmd = light.to_command(plan, start_clock="07:00", phase="morning")
cmd.describe()  # 07:00 起，30 min，0.8 kEDI（晨间短波富集…），60s 爬坡，35 min 自动熄灭
```

光谱三档：`morning`（短波富集）、`evening`（琥珀）、`night`（琥珀，≤10 lx）。

## 改后架构

```
L1 处方层（decision 给，execution 不改）
   方向 / 目标相移 / 时点窗口 / 单次剂量上限
        │
L2 当日适配层  to_segments()
   可行性门 → 时点平移(≤30 min) → 剂量减档 → 顺延/冻结
        │  产出：当日窗口 + 当日预算副本
L3 实时门控层  segment_gate()
   在窗口内分段开/关，不改任何参数
        │
   输出：LightSegment[] + 原因码 + 账本
```

数据结构：`DayContext`（当日）、`LiveState`（实时，是 `NightInput` 的超集）、
`PrescriptionWindow`（L1 交 L2 的窗口）、`DayBudget`（调用方持有的账本）、
`LightSegment`、`ExecutionResult`。

## 七步流程

| 步 | 判据 | 失败时 |
|---|---|---|
| 1 读入 | `Plan` + `DayContext` + `LiveState` + `DayBudget` | — |
| 2 可行性门 | 人在、灯可用、无禁忌 | `deferred`（不在家 / 设备未就绪）/ `refused`（跌倒 / 光敏药） |
| 3 时点平移 | ≤ 30 min 且 `same_lobe` | `refused`（`SHIFT_CROSSES_LOBE`） |
| 4 剂量减档 | 眩光 / 不耐受 → 0.7（或 0.5）档 | 只降不升 |
| 5 分段 | 30–90 min 拆 2–4 段，段间冷却 5 min（冷却从段长扣除） | — |
| 6 实时门控 | 两路确认 + 清醒/安抚需求 + 冷却够 + 预算够 | 该段 0 lx |
| 7 记账 | 累计剂量、段数、原因码 | — |

`segment_gate(state, mode="night")` 直接复用原 `night_gate()`，夜间是实时门控的特例。

**分段与冷却的窗口纪律**：段长 =（处方时长 − (n−1)×5 min）/ n，冷却从段长里扣，
保证「末段结束 = 起点 + 处方时长」。窗口不会被 (n−1)×5 min 的冷却延出——否则后移段
会侵蚀决策层算好的「距就寝 ≥3 h」余量。代价是总给光时长随段数略减（≤ 处方，符合 R3）。
剂量口径要分开看：`DayBudget.used_kedi_h` 是实际下发剂量（按扣掉冷却的段长求和），
比处方剂量少 (n−1)×5 min；决策层 `Plan.predicted_shift` 仍按处方剂量估算。
执行层不回写预测（R1/R3），引用相移预测时须标明「按处方剂量，非实测送达剂量」。

## 四种 status 与原因码（照护者要看到「为什么没给」）

| status | 含义 | 原因码 | 界面文案 |
|---|---|---|---|
| `executed` | 按处方执行 | `AS_PRESCRIBED` / `NIGHT_SOOTHING` | 已按处方给光；夜间安抚光不计入治疗 |
| `adjusted` | 平移/减档后执行，或预算截断后只发了部分段 | `LATE_WAKE_SHIFT` / `GLARE_DOWNGRADE` / `BUDGET_TRUNCATED` | 今日时点或剂量已下调，方向与处方一致；预算截断时余段停发 |
| `deferred` | 今日不执行，顺延 | `AWAY_FROM_HOME` / `DEVICE_NOT_READY` / `PLAN_NO_LIGHT` / `LIVE_GATE_BLOCKED` / `NIGHT_GATE_BLOCKED` | 今日不给光，保持监测，明日复评 |
| `refused` | 触发禁忌或超预算，转人工 | `FELL_TODAY` / `PHOTOSENSITIVE_MED` / `SHIFT_CROSSES_LOBE` / `BUDGET_EXCEEDED` | 需照护者确认后再决定，系统不自动给光 |

四种都必须带原因码，否则事后无法归因。文案同步在 `ui/app.js` 的
`EXECUTION_STATUS_TEXT` 与 `ui/index.html` 的「今日为什么没给光」表。
预算截断与时点平移 / 眩光降档同时发生时，`reason_code` 只保留
`BUDGET_TRUNCATED` / `BUDGET_EXCEEDED`：`ExecutionResult` 是单原因码契约，
平移量与降档后的照度仍记录在 `segments` 里，界面据此显示实际给光。要同时展示
两个原因码需改 payload 与 UI 契约，本轮未做。

## 账本放哪

`DayBudget` **由调用方传入并回收**，execution 只读输入账本，返回 `ExecutionResult.budget`
这个新副本（见 `DayBudget.copy()`）。不引入存储层、不破坏「层内无状态」，
与 `NightContext` 的传参方式一致。单测 `test_budget_owned_by_caller` 断言输入账本不被修改。

## 回退

- `mode="planned"`：原样翻译成单段，等价 `to_command()`；新路径失败时由调用方切回。
  **R2 预算检查不豁免**——记账前先 `can_afford(dose_full)`，超预算返回
  `refused` / `BUDGET_EXCEEDED`，回退只是换一条执行路径，不豁免模块级硬规矩。
  `mode="adaptive"` 一段都发不出时也返回同一原因码；已发过部分段则是
  `adjusted` / `BUDGET_TRUNCATED`（见 `test_budget_truncation_reports_reason`）。
- `mode="adaptive"`：本版新增行为。
- 拒绝率监控（>30% 自动回退）属调用方职责，execution 不持有全局状态、不统计跨调用比例。

## 夜间门控（`night_gate`，五个行为原样保留）

三级确认：睡眠垫 + ScanWatch + 照护者。**纯布尔 2-of-3 投票**（床垫 / 腕表 /
照护者确认三类通道任意两类为真即判确认觉醒）；`NightInput` 无时间戳，
结构上**没有时间一致性校验**（「±10 min 同向」旧表述不实，待事件时间戳接入后补）。

- 单设备通道或缺失 → **0 lx**
- 独居体现为 `caregiver_confirm=False`：仍须床垫 + 腕表两类**设备通道**同时确认；
  并非「独居即 0 lx」
- 确认觉醒之外还须叠加"有安抚需求"（离床 / 坐起 / 激越）——安静清醒不给光
- 5 min 冷却期，防反复亮灭

即使判断错误，光也被约束在 10 lx 以下、琥珀色、60 s 爬坡、20 min 自动熄灭，
并在出现睡眠征象后的下一个可判读单元内撤销（`revoke_on_sleep_sign`）。

**10 lx 的出处是 Brown 2022 的夜间暴露限制，作用是避免干扰睡眠，不是产生疗效。**
因此夜间照明不计入治疗剂量、不宣称相位效应——这句话必须写进任何对外材料。
`night_segments()` 只累加 `night_lx_min`，`used_kedi_h` 不变。

## 依从性

`feedback.adherence_response` 规定：依从性下降先归因（设备 / 方案 / 人 / 照护），
只许改时段、缩时长、拆分剂量或暂停；**不得提高照度或延长时长去"补"**——
分母本就是处方值，加剂量保证不了送达，还会撞辐照限值。

## 验收清单（Issue #39 第十一节，全部有单测）

- 单日累计剂量 ≤ 处方 × 1.2（含分段）→ `test_daily_total_within_cap`
- 平移 ≤ 30 min，且不跨叶 → `test_shift_clamped_to_30_min` / `test_shift_crossing_lobe_is_refused`
- 照度与时长只降不升 → `test_only_downgrade`
- 夜间照明不进 `used_kedi_h`，只累加 `night_lx_min` → `test_night_light_not_in_therapy_budget`
- 两路确认缺一 → 该段 0 lx → `test_two_channels_required`
- 四种 `status` 都有原因码且都能触发 → `test_all_four_status_trigger_with_reason_code`
- 预算截断如实给原因码（部分段 `BUDGET_TRUNCATED` / 全停 `BUDGET_EXCEEDED`）
  → `test_budget_truncation_reports_reason`
- `DayBudget` 由调用方持有，execution 内无全局状态 → `test_budget_owned_by_caller`
- 原 `night_gate` 五个行为全部保留 → `test_five_original_behaviors`
- 本文件同步更新

## 未实现

- 眼位照度计接入（当前剂量分母是"处方照度 × 时长"的标称值）
- ICNIRP 2013 逐波长加权计算：**光生物安全依赖灯具 IEC 62471 认证**
  （`config.safety.icnirp_note` 如实标注，此字段只作提醒，不构成数值安全上限）
- 灯具固件侧的爬坡曲线与失效回退
- 拒绝率 > 30% 的自动回退（需调用方持有跨调用统计）
