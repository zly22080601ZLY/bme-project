# 执行层

> 对应中期汇报 3.7、3.9 节与 Issue #39。代码：`adlight.execution.light`

> **v2 结构（ADR-0008，文档先行）**：execution 收敛为两步——先由 decision 的 `Plan` 算出
> 真正的光（`to_command`），再按照护者确认决定今天是否给光。旧 L2 当日适配、L3 实时门控、
> 夜间门控与 `feedback` 依从性条款全部删除；代码迁移在后续 PR 完成。

## 两步流程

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

## 处方 → 指令

```python
from adlight.execution import light

cmd = light.to_command(plan, start_clock="07:00", phase="morning")
cmd.describe()  # 07:00 起，30 min，0.8 kEDI（晨间短波富集…），60s 爬坡，35 min 自动熄灭
```

光谱三档：`morning`（短波富集）、`evening`（琥珀）、`night`（琥珀，≤10 lx）。

## v2 保留与删除

| 保留 | 说明 |
|---|---|
| `to_command`、`LightCommand`、`SPECTRUMS` | 把处方翻成灯指令 |
| (`v2`) `execute(plan, confirmation)` → `ExecutionResult(executed / deferred / nothing)` | 照护者确认门 |

| 删除（v2） | 为什么 |
|---|---|
| **L2 当日适配**：`DayContext`、`DayBudget`、`PrescriptionWindow`、`window_from_plan`、`same_lobe`、`to_segments` | 依赖照护者“当天状态”录入（已随 UI 简化删除）；v2 不做“当日打折扣” |
| **L3 实时门控**：`LiveState`、`SegmentDecision`、`segment_gate`、`to_night_input`、`night_segments`、`LightSegment` | 实时门控的输入（体动 / 腕表 / 照护者实时确认）未接入 |
| **夜间门控**：`night_gate`、`NightInput`、`NightDecision`、`revoke_on_sleep_sign` | 零调用、无设备数据源、无时间戳（“±10 min”结构上无法实现）、10 lx 非疗效 |
| 依从性条款（`feedback.adherence_response`） | `feedback` 层已删除 |

不再有：单日预算、时点平移、剂量减档、分段与冷却、实时门控、夜间照明。

## 验收清单（v2）

- [ ] `to_command` 输出正确（照度 / 时长 / 光谱 / 爬坡 / 自动熄灭）
- [ ] `give_light=False` → 不问照护者，`nothing`
- [ ] `accepted=False` → `deferred`，不亮灯
- [ ] `accepted=True` → `executed`
- [ ] `grep` 无以下残留：`DayContext` / `DayBudget` / `segment_gate` / `to_segments` / `night_gate` / `LightSegment`
- [ ] 本文件同步更新

## 未实现

- 眼位照度计接入（当前剂量分母是“处方照度 × 时长”的标称值）
- ICNIRP 2013 逐波长加权计算：**光生物安全依赖灯具 IEC 62471 认证**
  （`config.safety.icnirp_note` 如实标注，此字段只作提醒，不构成数值安全上限）
- 灯具固件侧的爬坡曲线与失效回退
- 拒绝率 > 30% 的自动回退（需调用方持有跨调用统计）
