# AGENTS.md — 给 AI 编码代理的仓库协作规则

> 本文件是给 AI 代理（Claude Code / Codex / DeepSeek Harness 等）在本仓库改动代码时的硬性约束。
> 人类成员请另看 `docs/dev-env.md`、`docs/00-report/team.md`、`docs/index.md`。

## 一句话背景

BME1101 课程项目 `adlight`：面向 AD 居家患者的准闭环自适应光疗系统，四层包
`sensing → decision → caregiver → execution`（v2，ADR-0008）。核心算法只依赖标准库；真实数据（RESILIENT）
**不入库**（`data/**` 已被 `.gitignore` 忽略）。

## 铁律（违反任何一条都算失败）

1. **只修改本次任务里明确点名/指定的文件**，未点名的文件一律不碰——包括「顺手格式化」「顺手修个小问题」「顺手补个 import」这类超出授权范围的改动也不行。层 owner 见 `docs/00-report/team.md`；跨层改动或想动未指定的文件，先停下向人确认。
2. **绝不 `git add .`**。只 `git add` 你实际改动的文件，逐条列出，避免把数据/缓存/密钥带进提交。
3. **绝不提交数据与凭证**：`data/**`、`.venv/`、`__pycache__/`、`.env*`、任何 token/密钥一律不进 git。
4. **不擅自改 `src/adlight/config.py`**。它是全项目参数唯一真相源；改任何参数都要人明确同意，
   并在提交说明里写清 参数名 / 旧值 / 新值 / 来源（LIT 文献 / SET 设定 / CONS 约束）。
5. **提交前必须跑测试且全绿**：
   `uv run python -m unittest discover -s tests -t tests`
6. **一个 PR 只动一个层**；跨层改动拆成多个 PR。
7. **改行为必须同步改对应层文档**（`docs/20-layers/**`）；涉及架构取舍时新增 ADR（`docs/90-adr/`）。
8. **只在自己的 feature 分支工作**，绝不直接改/推 `main`，绝不 `--force` push 任何共享分支。
9. 文档、报告、提交信息一律用**中文**；代码标识符用英文，注释可用中文但同一文件保持一致。
10. **AI 代提交时，作者身份必须是委托人**：用委托人本机的 `git config user.name` / `user.email`
    （即「一.4」里设的身份），不得改成 AI/agent 之类匿名身份，也不得改全局身份；
    否则本地 `git blame` / `git shortlog` 就分不清是谁的提交。
11. **凡抉择必有原因记录**：任何非显而易见的选择都要在对应文档里写明「为什么这么选」，
    不能只写结论。落点分工：参数取值 → `config.py` 的来源标注（LIT/SET/CONS，见铁律 4）；
    架构/方案取舍 → 新增 ADR（`docs/90-adr/`）；数据、样本、算法等其他抉择 →
    对应层文档（`docs/20-layers/**`、`data/dictionary/`）或报告。查不到来源的抉择先问人，
    不硬编码。

## 破坏性操作红线（额外）

- **不做任何破坏性提交**：不重写/删除已推送的历史、不 `git push --force`（含 `--force-with-lease`）
  到任何共享分支、不删除他人提交、不覆盖他人工作。
- **不执行会丢改动的命令**：`git reset --hard`、`git clean -fd`、`git checkout -- .` 等，
  除非人明确、逐条同意。
- **不删除文件 / 目录 / 分支**，除非本次任务里人点名要求删除该对象。
- **合并冲突时停下问人**，绝不选「保留我方(ours)」覆盖对方的改动。
- **提交前 `git diff --cached` 自检**：确认只改了该改的文件、没有误删、没把 `data/`、密钥、缓存带进去。

## 环境与运行

- 统一用 **uv**：首次 `uv sync`，之后所有命令都套 `uv run ...`；不要 `pip install` 到全局。
- 测试：`uv run python -m unittest discover -s tests -t tests`
- 演示 CLI：`uv run python -m adlight.cli plan --demo`
- 数据读取注意：原始 CSV 时间戳是 UTC 且多为倒序，`adlight.sensing.readers` 已做排序与时区转换，
  不要另写一套解析逻辑。

## 每个任务的改动流程

1. `uv sync`
2. `git switch -c <成员>-<主题>`（例如 `b-readers-tz`）
3. 改代码 + 同步改对应层文档
4. 跑测试直到全绿
5. `git add <具体文件> ...` → `git commit -m "<层>: <做了什么>"`
6. `git push -u origin <分支>`，去 GitHub 开 PR，按模板只勾一个层

## 提交信息格式

`<层>: <中文动词短语>`

层取值：`sensing` / `decision` / `caregiver` / `execution` / `ui` / `validation` / `scripts` / `docs` / `chore`。
示例：`decision: PRC 原点改为 CBTmin`；`docs: 补充 git 上手说明`。

## PR 标题格式

**PR 标题必须以「提交人」开头**，格式：`<成员代号>: <中文动词短语>`。

成员代号取 `A` / `B` / `C` / `D`（对应 `docs/00-report/team.md`）。AI 代开 PR 时，
成员代号是委托人的代号，不是 AI 自己。示例：`B: 修正时区排序`；`A: PRC 原点改为 CBTmin`。

## 不确定时怎么办

- 跨层影响 → 停下问人，不要自作主张改别的层。
- 参数来源不明 → 不要硬编码，回 `config.py` 查；查不到就问人。
- 数据相关 → 数据不进 git，需要时只读取本地 `data/`。
