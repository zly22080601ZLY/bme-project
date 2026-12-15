# 照护者终端（UI 设计说明）

> 原型在 [`ui/`](../../ui/)。零依赖、零构建，`ui/index.html` 双击即可打开。

## 这个界面要给谁看

**照护者**，不是医生、不是工程师。所以：

- 第一屏只回答一个问题：**今天几点开灯、开多久**
- 第二屏才解释为什么（PRC、锚点、约束）
- 任何"系统不确定"的地方必须显式画出来，而不是藏在细节里

## 面板与数据来源

| 面板 | 字段 | 代码 |
|---|---|---|
| 今日卡片 | `plan.give_light` / `plan.clock` / `plan.dose_kedi_h` | `decision/planner.build_plan` |
| 分型与策略 | `phenotype.label` / `strategy` / `reasons` | `decision/phenotyping` |
| PRC 图 | `curve[]`、`anchors.fused.cbtmin_clock` | `decision/prc_model.sample_curve` |
| 相位锚点 | `anchors.behavioral` / `thermal[]` / `fused` | `sensing/anchors.fuse` |
| 偏倚敏感性 | `bias_sensitivity[]` | `decision/planner.bias_sensitivity` |
| 误差预算 | `budget.table[]` / `budget.message` | `validation/error_budget` |
| 约束 | `plan.constraints[]` / `alternatives[]` | `decision/planner` |

数据由 `scripts/export_ui.py` 生成（同时写 `.json` 与 `.js`，后者是为了 `file://` 下能直接读）：
默认写 `ui/sample_plan.json` + `ui/sample_plan.js`（`window.__PLAN__`）；
`--target demo` 写 `ui/demo/today/plan.json` + `plan.js`（`window.TODAY_PLAN`，控制面板读取）。
数值全部来自后端 `config` / `cli.assemble`，前端不硬编码参数副本。

## 三个设计决定

**1. "不给光"是一张正常卡片，不是错误提示。**
`give_light = false` 时卡片左侧变灰、显示 0 lx 与原因，其余面板照常渲染。
系统拒绝给光是一个**有效结论**，UI 不应该把它画成故障。

**2. 偏倚敏感性必须露出来。**
这是这套系统最容易被误解的地方：单看"置信度 0.97"会以为很准，但把 b 扫一遍就会发现
推荐时点会漂。所以把它做成一条 11 格的横条，而不是塞进 tooltip。

**3. PRC 图用钟点作横轴，不用 τ。**
照护者不关心"距 CBTmin 3.7 小时"，只关心"07:15 开灯"。τ 留在 tooltip / 文档里。
CBTmin 用一条竖线标出，禁光区和无治疗窗用底色标出，这样"为什么不能在那个点给光"一眼可见。

## 照护者操作台（v2：只剩两次确认）

> **v2 结构（ADR-0008，文档先行）**：照护者的反向输入只剩两次确认。原「患者状态 / 用药变化 / 手动给光」三组输入删除；代码迁移在后续 PR 完成。

| 确认 | 输入（只读） | 输出 |
|---|---|---|
| ① 今日方案确认 | 给不给光、起止、剂量、一句理由、分型 | 执行 / 不执行（+ 自由文本原因） |
| ② 基线纳入确认 | **当日基线**（中位数 ± 四分位带）+ 常态性门标出的可疑项（stream / metric / z / 建议） | 每一项选 **纳入(1.0) / 降权(0.5) / 不纳入(0.0)** |

### 删除的三组输入

| 组 | 原字段 | 处置 |
|---|---|---|
| ① 患者状态 | 睡眠时长、夜间觉醒次数、日间嗜睡、傍晚激越、离床/跌倒 | **删除** |
| ② 用药变化 | 新增镇静药、β 阻滞剂、抗精神病药、房颤、备注 | **删除**（原触发 S5/S7；v2 已无事件驱动状态） |
| ③ 手动给光 | 起止时刻、照度、光谱 | **删除**（治疗光由 decision → 照护者确认门决定；如需照明控制，另作独立功能） |

### 前端校验（v2）

只校验两项确认的完整性：

- `PlanConfirmation.accepted` 必填；`accepted=false` 时 `reason` 选填（自由文本）
- `BaselineChoice.weights` 每个 stream ∈ {0, 0.5, 1}，默认 1

**不再在前端做时间域硬约束校验**——处方翻译与约束在 decision / execution 层。

### 导出的数据契约

```json
{
  "schema": "adlight.caregiver-input/2",
  "subject": { "pid": "SYN-001", "date": "2026-12-15" },
  "plan": { "give_light": true, "clock": { "...": "..." }, "dose_kedi_h": 0.38, "reason": "..." },
  "plan_confirmation": { "accepted": true, "reason": null, "confirmed_at": "2026-12-15T08:02:00+08:00" },
  "normality_hints": [
    { "stream": "sleep", "metric": "SE", "z": 2.1, "suggestion": "exclude" }
  ],
  "baseline_choice": { "weights": { "sleep": 0.5, "thermal": 1.0, "activity": 1.0 } }
}
```

`plan_confirmation.accepted = false` 时当日不执行（`deferred`），不亮灯。
`baseline_choice.weights` 的 0 / 0.5 / 1 分别为不纳入 / 降权 / 纳入。

### 本地保存

输入按 `adlight:caregiver:<pid>:<date>` 存在浏览器 localStorage，不上传。
换患者或换日期会读不到旧输入，这是有意的——避免把昨天的确认带到今天。

### 验证

```bash
node ui/check_logic.js   # 人工步骤：本机需 Node；CI 无 node，不跑此校验
```

旧脚本测的是 v1 交互（8 个硬约束场景 / S5 / S7）；v2 改为测两次确认与三选一权重，由对应 PR 更新。

## 尚未做

- 移动端适配只做了宽度断点，没有真机验证
- 没有接后端：数据是静态快照，刷新要重跑 `export_ui.py`
- 没有多语言
- 无障碍只做了第一轮（2026-12-10）：正文字号下限 13px、弱化文字对比度 ≥ 4.5:1、
  `:focus-visible` 保留可见轮廓（Firefox）、分段按钮补 `aria-pressed`；未做真机与
  完整 WCAG 审查
- **交互输入还不能驱动后端重算**：`cli.py` 尚无 `--input` 参数，导出的 JSON 目前需人工转交

## 六指标与演示默认值

demo 面板的六指标里，assemble 只产出睡眠中点（由 `bed_clock + sleep_end_t/2` 推导）；
效率 / WASO / 小睡 / 振幅 / 缺失率不产出，`export_ui.py` 在 metrics 节里写 null，
`card.js` 对这些字段按演示默认值展示并打「演示」标（`TODAY.metrics.demoBaseline`
为 true）。真实数据接入时由导出脚本一并写入，演示默认值即被替换。

## 怎么改

改 `ui/app.js` 的渲染函数即可，不要改数据结构——JSON 结构是 `cli.assemble` 的契约，
改结构要连带改 `scripts/export_ui.py` 与本文档的表格。
