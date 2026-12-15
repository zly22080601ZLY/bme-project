# 团队分工与分区 owner

> 进度与排期看 [`plan.md`](plan.md)；本文件只管「谁负责哪些文件」。

对应中期汇报表 5。仓库按**路径**划分 owner：**看文件在哪个目录，就知道是谁负责改**。
本表是唯一真相源，其他文档（`CONTRIBUTING.md`、`AGENTS.md`）都指向这里，不要另写一份。

## owner 速查（按路径）

| 路径 | owner | 角色 |
|---|---|---|
| `src/adlight/config.py` | A | 项目负责人 / 系统设计 |
| `src/adlight/decision/` | A | 系统设计 |
| `src/adlight/execution/` | A | 系统设计 |
| `src/adlight/cli.py` | A | 系统设计 |
| `src/adlight/sensing/` | B | 数据处理与算法仿真 |
| `src/adlight/validation/` | B | 数据处理与算法仿真 |
| `src/adlight/simulate.py` | B | 数据处理与算法仿真 |
| `src/adlight/io.py`、`metrics.py`、`quality.py`、`phase/` | B | 兼容层（转发到 sensing / validation） |
| `src/adlight/caregiver/`（v2；当前实现为 `feedback/`） | C | UI/UX 与前端原型 |
| `ui/` | C | UI/UX 与前端原型 |
| `scripts/` | B | 数据处理与算法仿真 |
| `data/`（含 `dictionary/`） | B | 数据处理与算法仿真 |
| `notebooks/`、`outputs/` | B | 数据处理与算法仿真 |
| `figures/` | D | 文献调研与报告统筹 |
| `docs/00-report/` | D | 文献调研与报告统筹 |
| `docs/10-literature/` | D | 文献调研与报告统筹 |
| `docs/15-products/` | C | 采集设备选型 |
| `docs/20-layers/sensing/` | B | 对应层 owner |
| `docs/20-layers/decision/`、`execution/` | A | 对应层 owner |
| `docs/20-layers/caregiver/`（v2；`feedback/` 为旧实现说明） | C | 对应层 owner |
| `docs/30-validation/` | B | 数据处理与算法仿真 |
| `docs/40-safety/` | A,B,C | 系统设计 |
| `docs/50-ui/` | C | UI/UX 与前端原型 |
| `docs/90-adr/` | A | 系统设计（架构决策） |
| 根目录 `README.md`、`CONTRIBUTING.md`、`AGENTS.md`、`pyproject.toml` 等 | A | 项目负责人 |

在`docs/40-safety/`各自寻找自己负责的layer并对照safety的表进行约束

## 测试与临时产物的归属

- `tests/` 按**被测模块的层**归对应 owner：`test_cosinor/ekf/quality/thermal` → B，
  `test_planner/prc_model` → A，`test_error_budget` → B。不要跨层改别人测的模块的测试。
- `outputs/`、`notebooks/` 是派生/临时产物，不设强 owner，但主要由 B 生成。

## 成员与角色

| 成员 | 角色 | 主责 |
|---|---|---|
| zly22080601ZLY | 项目负责人 / 系统设计 | 参数真相源、决策与执行层、安全、架构决策 |
| ldfdavid | 数据处理与算法仿真 | 感知层、验证、脚本、数据、兼容层 |
| C（gfyJohn，高斐杨） | UI/UX 与前端原型 | 照护者终端、照护者确认层、采集设备选型 |
| D（duyixuan321） | 文献调研与报告统筹 | 文献、报告、图 |

> C/D 账号按 `git log --format='%an <%ae>' | sort -u` 核实：
> C = 高斐杨，noreply 邮箱 `362599138+gfyJohn@users.noreply.github.com` 指向 GitHub 账号 gfyJohn；
> D = duyixuan321，提交邮箱为 163 邮箱，GitHub 账号名待 GitHub 侧最终确认（如不符请更正）。

## 提交纪律

1. 一个 PR 只动一个层（`sensing` / `decision` / `execution` / `feedback` / `ui` / `docs`）
2. 改行为必须同时改对应层文档，否则不合入
3. 参数只在 `config.py` 改，并注明来源类型（LIT / SET / CONS）
4. 新增"设定值"必须能被敏感性分析扫到

## 答辩分工（对应表 5）

- A：系统与算法总述
- B：代码、预处理、防误判
- C：照护者如何使用
- D：光疗为何有效、节律与 AD 关系
