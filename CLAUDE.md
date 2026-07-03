# google-colab-cli

Google Colab 的 CLI（PyPI 套件 `google-colab-cli`，指令 `colab`）：
從終端機開 CPU / GPU / TPU VM、執行本地程式碼、管遠端檔案、跑自動化管線。

## 佈局

- `src/colab_cli/`：Typer-based CLI，入口 `cli.py`，子指令在 `commands/`；
  另有 `auth.py`（oauth2 / adc 雙 provider）、`client.py`、`runtime.py`、`state.py`。
- `tests/`：pytest 單元測試；`integration/`：對真實 Colab 的 end-to-end repro 腳本。
- `docs/`：各子指令的設計文件（行為變更時必須同步更新）。
- `AGENTS.md`：本 repo 詳細的 agent 工作守則（架構、auth 細節、workflow），改碼前先讀。

## 指令

- 測試：`uv run pytest tests/`；lint：`uv run ruff check . --fix`。
- 整合測試：`uv run bash integration/repro_<name>/test.sh`（會配置真實 VM，跑完務必清掉）。

## 注意

- 全域 binary 在 `~/.local/bin/colab`（uv tool 安裝），可能 shadow repo 的
  editable install；在 repo 內一律用 `uv run colab ...` 並以 repo 為 CWD。
- 本地狀態在 `~/.config/colab-cli/`（sessions.json / settings.json / history/）。
