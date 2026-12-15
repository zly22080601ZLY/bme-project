# 安全约束与限幅

> 对应中期汇报 3.9 节。参数在 `adlight.config.SafetyParams`。
>
> 逐层对照见文末 [四层各自守住什么](#四层各自守住什么)。

## 三条硬约束

| 约束 | 值 | 触发后果 |
|---|---|---|
| 单日相移上限 | 0.5 h | 反解剂量时先满足，不满足则剔除候选 |
| 连续无有效数据 | 3 天 | 停光并转人工随访（`S6`） |
| 处方可回退 | — | 保留上一有效处方，异常时回退而不是重算 |

## 光暴露限幅

光生物安全**依赖灯具 IEC 62471 认证**；系统不实现 ICNIRP 2013 逐波长辐照度 /
累积剂量计算（已知缺口 4）。当前实现只在 `LightCommand.max_irradiance_note`
留了说明字段（与 `config.safety.icnirp_note` 同文），这一条必须在接入真实灯具前补上，
否则"安全"只是文档层面的。

## 夜间照明

```
night_illuminance_cap = 10.0   # melanopic EDI，Brown 2022
```

作用：避免干扰睡眠。**不是治疗效应**，不计入治疗剂量，不宣称相位效应。

## 临床联锁（S7）

房颤、急性病、眼科手术等触发 `clinical_interlock`，`build_plan` 直接返回不给光。
注意：房颤时的心率属"通道不适格"（节律性丢失、不能作相位锚点），由联锁停用，
**不借权重 v 的取值来判**——否则服镇静药的患者会因 v 一项丢掉主要锚点。

## 降级不是关灯

安全模式（`S6`）**不停止工作**，而是冻结处方、保留监测。停止监测等于把患者从系统里"弄丢"。

## 需要人工确认的边界

- 首次启用、换季（光照环境变化）、新增镇静药 → 重算基线与阈值
- 照护者确认不执行 → 当日跳过（`deferred`）；连续拒绝不再计数（v2 已删除拒绝计数）
- 日落综合征当晚的数据：存储层保留、相位估计降权但不置零；
  是否计入基线由照护者勾选（v2，事件档案已删除）

---

## 四层各自守住什么

安全不是第五层——层是数据流方向，安全在每一层**设约束**（对应报告图 1 底部那条横线）。
下表把每条约束钉到具体代码位置，回答“安全怎么保证”。

### 感知层 `sensing`

| 约束 | 判定位置 | 触发后 |
|---|---|---|
| 有效性门：物理不可能值、伪迹 ≥50%、缺失 ≥90% → **删除**，且必须带原因码 | `sensing/validity.py`（v2 迁入；当前 `decision/gates.py`） | 该段不进任何后续计算 |
| 常态性门：偏离 ≥2 SD → **只标记，不删除** | `decision/gates.py`（`normality_gate`） | 提示“建议不纳入基线”（v2；不再写事件档案） |
| 通道不适格：`q·a·c < 0.3` 的通道不参与相位估计 | `decision/state_machine.py`（`Channel.eligible`） | 该通道剔除 |
| 至少保留一个通道 | `decision/state_machine.py`（`channel_weights`） | 全被排除则降级到固定锚点，不用相位估计 |
| 温度通道方向检验：夜间 DPG 均值 − 日间 ≥ 0.4 °C | `sensing/thermal.py`（`diagnose`，`config.anchor.thermal_direction_gate`） | 不过则整条温度链路弃用 |
| 温度通道增益门：峰谷差 ≥ 0.8 °C | `sensing/thermal.py`（`diagnose`，`config.anchor.amplitude_gate`） | 同上（效应器受损时可见地失效） |
| 单族估计不得声称可靠性 | `sensing/anchors.py`（`fuse`） | `notes` 写入“无跨族校验” |

### 决策层 `decision`

| 约束 | 判定位置 | 触发后 |
|---|---|---|
| 单日相移 ≤ 0.5 h | `decision/planner.py`（`build_plan` / `target_shift`） | 反解剂量时先满足；反解失败即剔除候选 |
| CBTmin 邻域禁光：圆周距离 < 1.7 h | `decision/planner.py`（`_hard_filters`） | 候选剔除 |
| 无治疗窗 τ ∈ (6.7, 12.7) | `decision/planner.py`（`_hard_filters`） | 候选剔除 |
| 后移段距就寝 ≥ 3 h | `decision/planner.py`（`_hard_filters`） | 候选剔除 |
| 与睡眠段重叠（含 0.5 h 间隔） | `decision/planner.py`（`_overlaps_sleep`） | 候选剔除 |
| 单次剂量 ≤ 1.5 kEDI·h | `config.planner.max_executable_dose` | 超上限按上限截断（不是剔除，见 planner 模块 docstring） |
| 弃权：最优候选比“不给光”好不过 0.05 h | `decision/planner.py`（`build_plan`，`ambiguity_margin`） | 输出“今日不给光” |
| 维持模式：σ_tau > 1.2 h（`bias_robust_width`）→ 单日上限压到 0.25 h | `decision/planner.py`（`build_plan`） | 只做维持，不做纠正 |
| 降级：σ_tau ≥ 3.0 h → 安全模式（缺失率不再单独触发降级） | `decision/gates.py`（`degrade`） | 冻结处方、保留监测 |
| 连续 3 天无有效数据 → 停光 | `decision/state_machine.py`（`next_state`） | S6 并转人工随访 |
| 临床联锁（房颤、急性病、眼科手术） | `decision/state_machine.py`（`next_state`） | S7，一律不给光 |

判据同源：`cli.assemble` 把 σ_tau 按 0.001 h 量化后，同一个值同时传给
`gates.degrade`、`state_machine.next_state` 与 `planner.build_plan`；
`plan_real.build_card` 是离线卡片，同样量化后传给 `degrade` 与 `NightContext`
（不调 `next_state`，卡片里没有状态机）。两处 `degrade` 都收 `cfg`，读
`cfg.planner.bias_robust_width`，恰等于 1.2 h 不降档，`build_plan` 用同一个
`>` 边界。`degrade.factor` 只供 UI 展示，不回写决策。

### 执行层 `execution`

| 约束 | 判定位置 | 触发后 |
|---|---|---|
| 夜间照明 ≤ 10 lx（melanopic EDI） | `execution/light.py`（`night_gate`，`config.safety.night_illuminance_cap`） | 硬上限，不计入治疗剂量 |
| 三级确认：两类通道 ±10 min 同向 | `execution/light.py`（`night_gate`） | 单设备通道或缺失 → 0 lx |
| 确认觉醒之外还须“有安抚需求” | `execution/light.py`（`night_gate`） | 安静清醒不给光 |
| 5 min 冷却期 | `execution/light.py`（`night_gate`） | 防反复亮灭 |
| 60 s 爬坡、20 min 自动熄灭 | `execution/light.py`（`LightCommand`） | 即使判断错误，暴露量有界 |
| 处方可回退 | （待实现） | 保留上一有效处方 |
| ICNIRP 辐照度与累积剂量 | `execution/light.py`（仅说明字段） | **未实现逐波长计算** |

### 照护者确认层 `caregiver`（v2，替代原 `feedback`）

| 约束 | 判定位置 | 触发后 |
|---|---|---|
| 方案确认只决定今天执行与否，**不改方向、不改剂量** | `caregiver/confirm.py`（`PlanConfirmation`） | `False` → 当日 `deferred`，不亮灯 |
| 基线纳入勾选只影响基线，**不影响当日执行** | `caregiver/confirm.py`（`BaselineChoice`） | 为 `False` 的那一路不进基线 |
| 不做归因、不建事件档案、不算依从性 | — | v2 已删除（见 ADR-0008） |

### 横切

| 约束 | 现状 |
|---|---|
| 参数唯一来源 `config.py`，禁止在层内写死阈值 | ✅ 已遵守（例外已修复：2026-12-10 收编 `thermal.py` 硬编码的方向门槛 0.4 °C、晨降沿 0.5 °C 与 `ekf.py` 的噪声/先验参数，见 `config.anchor.thermal_direction_gate` / `morning_fall_drop` / `config.EKFParams`；此前这两处曾违反本条） |
| 每个参数标注 LIT / SET / CONS | ✅ 已遵守 |
| 新增设定值必须能被敏感性分析扫到 | ⚠️ `bias_upper_by_phenotype` 尚未纳入扫描 |
| 安全参数只定义一次 | ✅ 已修：`SafetyParams.max_shift_per_day` 已删，唯一来源为 `PlannerParams.max_shift_per_day`（2026-12-03，见 `param-provenance.md` F2）。删除与 `TargetParams` 新增同在 #36，本条在 #36 合入后核实 |

### 一句话

> 这张表就是“安全线”的实证：它有 30 条约束、散在 4 层 8 个文件里。
> 所以它**不能是第五层**（会破坏单向依赖），但**必须有一张这样的总表**，
> 否则“安全怎么保证”永远答不出一个具体位置。
