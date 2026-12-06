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

---

## CHG-002 — 支持多格式简历解析（DOCX / TXT / MD）与 PDF 扫描件诊断

- **提交类型**：`feat(parser)`
- **变更原因**：
  1. 原有解析器仅支持带文本层的 `.pdf`，无法处理国内求职场景极常见的 `.docx` Word 简历（且很多中文 Word 简历把教育/实习经历放在表格里）以及 `.txt`/`.md` 文本简历。
  2. 原实现遇到加密 PDF 或几乎无文本的扫描版 PDF 时缺少清晰诊断提示。
- **改前 vs 改后**：
  - **改前**：`resume_parser.py` 只有 `extract_resume_text(pdf_bytes)`，仅提取 PDF 文本层。
  - **改后**：保留 `extract_resume_text` 向后兼容，新增 `ResumeExtraction` 数据类、`SUPPORTED_RESUME_EXTENSIONS` 与 `extract_resume_from_file(file_bytes, filename)`：
    - `.pdf`：检测加密状态并尝试空密码解密，提取每页文本；当总非空白字符数 `< 80` 时输出低文本/可能为扫描件提示。
    - `.docx`：按顺序提取正文段落与表格单元格内容，基于底层 `cell._tc` 去重合并单元格，避免信息重复或遗漏。
    - `.txt` / `.md`：拦截包含 `\x00` 的伪装二进制文件，依次兼容 `utf-8-sig`、`utf-8`、`gb18030` 编码。
- **涉及文件**：
  - `resume_parser.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_resume_parser.py`（于 `CHG-007` 补齐）覆盖 `.pdf`、`.docx`（段落+表格+合并单元格）、`.txt`（UTF-8/GB18030）、`.md` 及异常格式场景。
