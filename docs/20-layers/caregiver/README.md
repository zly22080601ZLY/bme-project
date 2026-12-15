# 照护者确认层

> 对应中期汇报 3.8 节（v2 结构，ADR-0008）。代码目标：`adlight.caregiver.confirm`
> **状态**：文档先行；当前 `src/adlight/feedback/` 仍为旧实现（v1），迁移见 ADR-0008。

## 只做两次确认

| 确认 | 输入（只读） | 输出 |
|---|---|---|
| ① 今日方案 | 给不给光、起止、剂量、一句理由、分型 | 执行 / 不执行（+ 自由文本原因） |
| ② 基线纳入 | **当日基线**（中位数 ± 四分位带）、睡眠 / 皮温 / 活动 三路今天有没有数据、**常态性门标出的可疑项**（z、建议） | 对每一项选 **纳入 / 降权 / 不纳入**（默认纳入） |

**不再做**：事件分类、归因、依从性打分、相移代理、拒绝计数。

## 契约

```python
@dataclass(frozen=True)
class NormalityHint:               # 决策层常态性门产出，给照护者看
    date: str
    stream: str                    # sleep / thermal / activity
    metric: str                    # 如 SE / WASO / cbtmin
    z: float
    suggestion: str                # include / downweight / exclude（只是建议）

@dataclass(frozen=True)
class PlanConfirmation:
    date: str
    accepted: bool
    reason: str | None = None      # 自由文本，不分类、不归因
    confirmed_at: str | None = None

@dataclass(frozen=True)
class BaselineChoice:
    date: str
    weights: dict[str, float] = field(
        default_factory=lambda: {"sleep": 1.0, "thermal": 1.0, "activity": 1.0}
    )                              # 0.0 = 不纳入；0.5（weight_down）= 降权；1.0 = 纳入
```

| 输出 | 给谁 | 怎么用 |
|---|---|---|
| `PlanConfirmation.accepted` | execution | `False` → 当日跳过（`deferred`），不亮灯 |
| `BaselineChoice.weights` | 感知层的 Baseline 更新 | **0.0** 不进基线、**0.5** 以降权进入加权中位数/四分位、**1.0** 正常进入 |

规则：两者互相独立——**不执行 ≠ 不入基线**，**不入基线 ≠ 不给光**；权重只影响基线更新，不影响当日执行。

## 基线的三选一（v2.1）

```
UI 显示：当日基线（中位数 ± 四分位带）
    +
常态性门提示：昨夜 SE 偏 2.1 SD → 建议「不纳入」
    ↓ 照护者三选一
 纳入(1.0)  /  降权(0.5)  /  不纳入(0.0)
```

- 默认全部 **1.0**（不操作 = 全纳入，与 v1 行为一致）
- 权重为 0 的数据仍保留，只是不进基线
- 降权默认值 `weight_down` 放 `config`（SET），可调

## 为什么删掉归因（v2）

- 归因（device / protocol / person / caregiver）需要证据链与人工复核，居家场景里多数事件**无法定性**；
- 归因一旦错了，会触发错误的动作（修设备 / 拉黑时段）；
- 照护者实际能提供的只有两件事：**今天做不做**、**这些数据算不算**。

所以 v2 删除 `Event`（含 `attributed_to`）、`Adherence`、`PhaseProxy`、
`CaregiverFeedback` 与 `adherence_response`，只保留两个确认。

## 与各层的关系

- **decision → caregiver**：只读 Plan + `NormalityHint[]`，不写回
- **caregiver → execution**：`accepted`（执行 / 不执行）
- **caregiver → 感知层基线更新**：`BaselineChoice.weights`（经编排层传入，不建立模块依赖）
- **临床禁忌**：由“照护者不执行”承担；原 S5（用药暂停）/ S7（临床联锁）在 v2 不再自动触发

## 已知缺口

- 当前代码仍是 `feedback/`（v1）；迁移分三步，见 ADR-0008
- 权重粒度是 **stream 级**（sleep / thermal / activity）；尚未支持按夜或按指标单独设权
