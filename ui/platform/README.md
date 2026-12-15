# 照护者平台（v2，可交互）

零依赖单页：双击 [`index.html`](index.html) 即可，或 `python -m http.server` 后访问 `/platform/`。

## 它做什么

只做 v2 的两次确认（ADR-0008）：

1. **今日方案**：执行 / 不执行（+ 自由文本原因）
2. **基线纳入**：睡眠 / 皮温 / 活动，各选 纳入(1.0) / 降权(0.5) / 不纳入(0)

输入只存本机 `localStorage`（键 `adlight:platform:SYN-001`），不上传；不归因、不记录患者状态/用药/手动给光。

## 交互

| 操作 | 效果 |
|---|---|
| 点「执行」/「不执行」 | 立即保存并写入「历史」，顶部 pill 显示确认状态 |
| 改任一基线权重 | 加权中位数 / IQR / 样本数即时重算，图上的基线带跟着移动 |
| 点提示的「采纳建议」 | 把该路权重设为提示建议值（纳入/降权/不纳入） |
| 顶部 tab | 今日 / 基线 / 历史 / 设置与导出 |
| 导出确认 JSON | 下载 `caregiver-input-<pid>-<date>.json`，schema `adlight.caregiver-input/2` |
| 导入 JSON | 恢复 `plan_confirmation` / `baseline_choice` / `history` |
| 恢复默认 | 清空本机状态（不动演示数据文件） |

## 文件

- [`data.js`](data.js) — 演示数据（合成 SYN-001：今日方案 + 近 14 夜三路序列 + 常态性提示）
- [`app.js`](app.js) — 交互与加权分位数、SVG 图、导入导出
- [`platform.css`](platform.css) — 样式

数据为合成示例，仅演示流程，不得用于任何精度或疗效结论。
