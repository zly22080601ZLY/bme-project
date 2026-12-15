# 运行环境

统一用 **uv** 管理（Mac / Windows 相同），不再使用 `pip install`。

## 一次性安装 uv

- macOS：

  ```bash
  brew install uv
  # 或者：curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

- Windows（PowerShell）：

  ```powershell
  powershell -c "irm https://astral.sh/uv/install.ps1 | iex"
  ```

装完重开终端，`uv --version` 能打印版本即成功。

## 首次拉取并建环境

```bash
git clone git@github.com:zly22080601ZLY/bme-pro.git   # SSH；HTTPS 用 PAT 也行
cd bme-pro
uv sync   # 按 .python-version（3.12）+ uv.lock 建出完全一致的环境
```

`uv sync` 会把 `dev` / `data` / `plot` 三组依赖全装上（见 `pyproject.toml` 的
`[tool.uv] default-groups`），所以 Mac 和 Windows 装出来是同一个 Python 3.12 + 同一份依赖。

## 日常命令

```bash
uv run python -m adlight.cli plan --demo               # 生成次日方案（合成数据）
uv run python -m adlight.cli plan --demo --no-thermal  # 对照：只用行为锚
uv run python -m unittest discover -s tests -t tests   # 246 项测试（2026-12-15 复核）
uv run python scripts/export_ui.py                     # 导出 UI（或直接双击 ui/index.html）
```

原则：所有命令都套 `uv run`，不要裸 `python` / `pip`，避免用错解释器。

## 真实数据

原始数据（RESILIENT 队列，73 人）**不入库**。每人从组长处拿到数据后，放到
`data/Sleepmat_Watch_Data/<pid>/`，结构与 `data/README.md` 一致，git 会自动忽略。

## 常见问题

**`ModuleNotFoundError: No module named 'adlight'`**
先 `uv sync`；并确认命令是 `uv run ...` 而不是裸 `python`。

**控制台中文乱码（Windows）**
`adlight.cli` 已对 stdout 做 `errors="replace"`；要完整显示字符，先设
`$env:PYTHONIOENCODING="utf-8"`。

**`ImportError: Start directory is not importable: 'tests'`**
从仓库根目录跑：`uv run python -m unittest discover -s tests -t tests`。

**整文件都显示成改动 / 换行符告警**
仓库已带 `.gitattributes` 强制 LF。若本地已被 CRLF 污染，设 `git config core.autocrlf false`
后重新拉取。

**uv 提示 Python 版本不对**
`.python-version` 锁了 3.12；`uv python install 3.12` 会自动补装。
