# 文档总索引

本仓库的文档按「报告章节」与「系统分层」两个维度组织，两条索引并存，便于答辩时按章节找、开发时按层找。

## 一、按报告章节

| 报告 | 文档 | 代码 |
|---|---|---|
| 摘要 / 一、背景与光疗动机 | [`10-literature/`](10-literature/README.md) | — |
| 3.2 感知层 / 5.1 数据 | [`15-products/`](15-products/README.md) | 采集设备选型（原始数据、双点皮温） |
| 二、技术问题与工程壁垒 | [`20-layers/sensing/`](20-layers/sensing/README.md) | `adlight.sensing` |
| 3.3 两道门 | 有效性门 → [`20-layers/sensing/`](20-layers/sensing/README.md)；常态性门 → [`20-layers/decision/`](20-layers/decision/README.md) | `adlight.sensing.validity`（v2）/ `adlight.decision.gates` |
| 3.4 基线与分型 | 基线 → [`20-layers/sensing/`](20-layers/sensing/README.md)；分型 → [`20-layers/decision/`](20-layers/decision/README.md) | `adlight.sensing.baseline`（v2）、`adlight.decision.phenotyping` |
| 3.5 PRC 与次日方案 | [`20-layers/decision/`](20-layers/decision/README.md) + [`decision/prc-curve.svg`](20-layers/decision/prc-curve.svg) | `adlight.decision.prc_model`、`planner` |
| 3.6 三参照权重与模式判定 | [`20-layers/decision/`](20-layers/decision/README.md) | `adlight.decision.planner`、`state_machine` |
| 3.7 执行层与照护者确认门 | [`20-layers/execution/`](20-layers/execution/README.md) | `adlight.execution.light` |
| 3.8 照护者确认层 | [`20-layers/caregiver/`](20-layers/caregiver/README.md) | `adlight.caregiver.confirm`（v2） |
| 3.9 安全约束 | [`40-safety/`](40-safety/README.md) | `adlight.config.SafetyParams` |
| 四、创新点 | [`90-adr/`](90-adr/README.md) | 决策记录 |
| 五、验证方案 | [`30-validation/`](30-validation/README.md) | `adlight.validation` |
| 六、分工与计划 | [`00-report/team.md`](00-report/team.md)、[`00-report/plan.md`](00-report/plan.md) | — |

## 二、按系统分层

```
sensing   →  validity / anchors / thermal / baseline / phase / quality / io / readers
decision  →  gates（常态性门）/ phenotyping / prc_model / planner / state_machine
caregiver →  confirm（今日方案确认 / 基线纳入确认）
execution →  light（光参数 + 照护者确认门；夜间门控 v2 删除）
公共      →  circular（圆周统计单一实现源：wrap / wrap_pm / circular_median）
```

> **v2 结构（ADR-0008，文档先行）**：照护者确认层替代原反馈层；有效性门与 `Baseline`
> 迁入感知层。当前代码仍为 v1（`feedback/`、`decision/gates.py` 里的 `validity_gate` 与
> `Baseline`），迁移见 [`90-adr/0008-caregiver-confirm-v2.md`](90-adr/0008-caregiver-confirm-v2.md)。

层的边界只允许单向依赖：`sensing → decision → caregiver → execution`，反向依赖一律视为设计缺陷。
照护者回传的基线勾选由编排层带入感知层的基线更新，不建立模块依赖。
圆周统计已收敛到单一实现 `src/adlight/circular.py`（2026-12-10：`anchors` 与
`planner` 曾各有一份 `circular_median` 且算法不同，边界行为不一致，已统一）。

## 三、约定

- 文档与代码同 PR 更新：改了行为就改对应层文档，否则 PR 不合入
- 参数只写在 `src/adlight/config.py`，文档里引用而不复写数值
- 每个"设定值"都必须能被敏感性分析扫到，否则不写进代码
- 数字要么来自代码运行结果，要么标注文献出处；两者都不要的口头数一律不许进文档

## 四、其他

- [`dev-env.md`](dev-env.md) —— 运行环境与常见问题
- [`param-provenance.md`](param-provenance.md) —— 全部参数的数据来源审计（答辩查数用）
- [`00-report/`](00-report/README.md) —— 中期报告与终稿归档
