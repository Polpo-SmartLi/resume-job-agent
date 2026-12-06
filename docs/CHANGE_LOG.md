# 项目变更详细台账 (Change Log)

本文件记录 `resume-job-agent` 在协作改进过程中的每一次原子变更，配合根目录 [CHANGELOG.md](../CHANGELOG.md) 与 Conventional Commits 提交历史使用，确保每一项修改原因清晰、前后可对比、验证可追溯。

---

## CHG-001 — 建立跨平台工程基线、环境变量模板与三层变更记录体系

- **提交类型**：`chore(project)`
- **变更原因**：
  1. 原仓库仅提供 Windows PowerShell 启动方式与单一 `requirements.txt`，缺少 macOS/Linux 指引、`.env.example` 模板及测试依赖定义。
  2. 缺少规范的变更台账，不利于多人协作 Review 每一处演进。
- **改前 vs 改后**：
  - **改前**：仅有 Windows 启动说明，缺少 `.env.example`、`requirements-dev.txt` 及 `.DS_Store`/`.pytest_cache/` 忽略规则；无变更记录文件。
  - **改后**：补充 macOS/Linux/Windows 全平台启动命令与测试指令；新增 `.env.example`（含 `DEEPSEEK_API_KEY`、`DEEPSEEK_JOB_SEARCH_MODEL`、`DEEPSEEK_TIMEOUT`、`DEEPSEEK_MAX_RETRIES`）；固定 `python-docx==1.2.0` 与 `python-dotenv==1.2.4` 依赖并新增 `requirements-dev.txt`（`pytest==9.2.0`）；建立 `CHANGELOG.md` 与 `docs/CHANGE_LOG.md`。
- **涉及文件**：
  - `.gitignore`
  - `.env.example`
  - `requirements.txt`
  - `requirements-dev.txt`
  - `README.md`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 本地 Python 3.14.3 `.venv` 成功安装 `requirements.txt` 与 `requirements-dev.txt` 全部依赖。
