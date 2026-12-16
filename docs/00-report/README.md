# 报告归档区

> 进度与排期看 [`plan.md`](plan.md)；分工看 [`team.md`](team.md)。
> 本目录放终稿、章节稿与答辩材料；文献全文在 `docs/10-literature/deliverable/`。

## 当前交付物（2026-12-10）

| 文件 | 对应任务 | 内容 |
|---|---|---|
| `final-draft-2026-12-10-v1.md` | A6、B5、C4、D6 | 终稿技术章节整合稿：3.3–3.6、5.1–5.5、已知缺口 |
| `final-2026-12-16-v2.md` | v2 终稿 | 十页内技术终稿：四层结构、公式、数据清单、敏感性与鲁棒性分析清单、产物与缺口（数值不复制） |
| `talk-a.md` | A8 | 系统与算法总述讲稿（5 min） |
| `talk-b.md` | B7 | 代码、预处理、防误判讲稿（5 min） |
| `talk-c.md` | C7 | 照护者如何使用讲稿（5 min） |
| `talk-d.md` | D8 | 光疗为何有效、节律与 AD 讲稿（5 min） |
| `defense.pptx` | D8 | 答辩 PPT（10 页，每页一句话主张） |

答辩 PPT 的源工程在 `slides/`（`01–10.slide` 与 `DESIGN.md`）和 `assets/`（从 `figures/` 复制的证据图）；
成品是本目录下的 `defense.pptx`，重做时按 `slides/` 里的页序逐页写入即可。

文献定稿 `../10-literature/deliverable/final-10pages-2026-12-10-v1.md`（D6）；
§4 / §5 单篇稿在同目录 `w2-s4-*.md` / `w2-s5-*.md`。

## 命名

`<类型>-<YYYY-MM-DD>-vN.md`，例如 `final-draft-2026-12-10-v1.md`。
定稿不用 `draft` 后缀；版本只增不覆盖。

## 规则

1. 每个数字都要能在 `outputs/README.md` 找到生成命令。
2. 条件界与点估计分开写；本期无 DLMO / 真实皮温，不写「已验证」。
3. 文献引用键必须与 `docs/10-literature/refs.bib` 一致，正文用 `[@key]`。
4. 终稿 ≤ 10 页；超页先压文献 §2，不动 §5。
5. 讲稿按 5 min 切段，每段一句主张；问答预备写在末尾。

## 状态

M1–M3 的本地交付物已齐（见 `plan.md` 第十一节）；M4 终稿与 M5 答辩材料
按本目录文件执行，`plan.md` 状态列已全部改为 ✅。
