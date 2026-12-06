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

---

## CHG-003 — 升级格式容错的严格原文校验（防 PDF 换行与 Markdown 误杀）

- **提交类型**：`fix(grounding)`
- **变更原因**：
  1. 原有 `normalize_evidence` 与 `company_jobs.ground` 仅做空格折叠子串匹配，遇到 PDF 跨行断词、中英文之间多余/缺失空格、全半角标点差异，或企业抓取页面中的 Markdown 粗体/链接/列表标记时，会直接判为“未通过原文校验”，导致大量真实匹配的岗位被误杀。
  2. 原校验也没有最低有效字符数限制，极短单字或纯符号有偶然命中的风险。
- **改前 vs 改后**：
  - **改前**：`job_recommendation.py` 与 `company_jobs.py` 各自实现简单的 `" ".join(text.split())` 子串包含判断。
  - **改后**：抽取统一模块 `text_grounding.py`（提供 `PreparedText`、`normalize_evidence`、`strip_markdown_noise`、`compact_for_matching`、`is_grounded`）：
    - 先保留精确规范化子串检查，再通过去除 Markdown 标记（`[label](url)`、`#`、`**`、列表符号）、统一中英文常见标点及消融 CJK 相邻空白的严格原文比对。
    - 强制要求至少 2 个有效字母/数字/汉字字符（`min_chars=2`），绝不放行模型编造或泛化改写内容。
    - `job_recommendation.py` 与 `company_jobs.py` 统一复用 `is_grounded`，并保持 `normalize_evidence` 向后兼容导出。
- **涉及文件**：
  - `text_grounding.py`（新增）
  - `job_recommendation.py`
  - `company_jobs.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_grounding.py`（于 `CHG-007` 补齐）验证 PDF 换行、中英空格、Markdown 链接/加粗及编造引文拦截。

---

## CHG-004 — 增强网络重试、24365 城市软降级与首轮零结果自动改词 Agent 闭环

- **提交类型**：`feat(agent)`
- **变更原因**：
  1. 原有 `ncss_jobs.get` 与 `deepseek_web.request_tool` 无任何重试与 `User-Agent`，遇偶发网络抖动或 429/5xx 即直接报错丢结果。
  2. 原 `ncss_jobs.resolve_area` 若未匹配到城市字典会直接抛出 `RuntimeError` 中断 24365 全部搜索；且 `ChatOpenAI` 固定 `timeout=30, max_retries=0` 且不加载 `.env`。
  3. 当简历提取的首轮冷门搜索词在 24365 搜不到职位时，缺乏自动放宽检索词的重试机制。
- **改前 vs 改后**：
  - **改前**：单次请求无重试；地区词未命中直接阻断 24365 检索；首轮 0 结果直接结束；`.env` 需手动导出。
  - **改后**：
    - `ncss_jobs.py` 增加 `User-Agent` 与 HTTP 429/5xx 及超时指数退避重试（默认最多重试 2 次）；新增 `resolve_area_optional` 与 `search_ncss_with_warnings`，城市未命中时软降级为不限城市检索并返回明确提示（保留 `resolve_area` 与 `search_ncss` 兼容接口）。
    - `deepseek_web.py` 的 `request_tool` 保留 `NoRedirect` 安全边界并增加瞬断重试。
    - `job_recommendation.py` 自动加载 `.env`（`load_dotenv(override=False)`），支持 `DEEPSEEK_TIMEOUT`（默认 45s）与 `DEEPSEEK_MAX_RETRIES`（默认 2）；新增 `RefinedQueries` 与 `_fetch_ncss_with_refinement`，在 24365 接口正常但首轮返回 0 个岗位时自动调整通用搜索词重试 1 次并追加透明提示。
- **涉及文件**：
  - `ncss_jobs.py`
  - `deepseek_web.py`
  - `job_recommendation.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_ncss_and_sources.py` 与 `tests/test_recommendation_pipeline.py`（于 `CHG-007` 补齐）验证城市软降级与首轮零结果自动改词闭环。

---

## CHG-005 — 多源并行检索、分批匹配防超时、跨平台去重与全局评分排序

- **提交类型**：`perf(pipeline)`
- **变更原因**：
  1. 原流程按 24365 → 企业官网 → 地方公共招聘 → 国聘严格串行抓取，多选渠道时总耗时线性累加。
  2. 原 `rank_candidates` 把所有候选 JD 一次性塞入单次 DeepSeek 请求，候选数多时极易超时并导致整批岗位全部变为“未完成模型评估”；同时企业官网与平台岗位分开排序，导致展示顺序割裂且可能出现跨平台重复岗位。
  3. 原入口 `recommend_jobs` 无阶段进度回调，前端只能显示静态旋转等待。
- **改前 vs 改后**：
  - **改前**：串行抓取各渠道；企业岗位与平台岗位分两组独立排序且未跨组去重；单次请求评估全部候选；无进度回调。
  - **改后**：
    - 使用 `ThreadPoolExecutor` + `as_completed` 并行抓取所有启用渠道，并在**主线程**安全调用可选 `progress_callback(stage_key, message)`（避免 Streamlit 子线程上下文错误）。
    - 跨所有来源按 `(company, title, location)` 统一去重，优先保留描述更完整的记录。
    - `rank_candidates` 支持按 `batch_size=10` 自动分批并发评估，单批异常不影响其他批次，最终将所有匹配项按 `(score, has_description)` 降序全局排序。
- **涉及文件**：
  - `job_recommendation.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_recommendation_pipeline.py`（于 `CHG-007` 补齐）验证并行回调、>12 候选分批合并、跨源去重及全局排序。

---

## CHG-006 — 升级双语 Streamlit 交互体验与 Markdown / CSV 报告导出

- **提交类型**：`feat(ui)`
- **变更原因**：
  1. 原页面仅支持上传 PDF、无 `.env` 自动加载与环境变量状态显示、搜索时只有静态旋转提示、没有展示模型已生成的 `score` 匹配度，也不支持对结果做筛选或导出留存。
  2. 用户修改城市或补查勾选框但尚未重新搜索时，页面不会提示当前结果对应旧条件。
- **改前 vs 改后**：
  - **改前**：仅接受 `.pdf`；使用 `st.spinner` 静态等待；推荐卡片不展示匹配分数；无筛选条与导出按钮；`app.py` 不读取 `.env`。
  - **改后**：
    - 新增 `export_utils.py`，提供 `export_results_markdown` 与 `export_results_csv`（`utf-8-sig` 编码确保 Excel 打开中文不乱码）。
    - `app.py` 启动加载 `.env` 并在「API 配置」中提示是否已检测到 `DEEPSEEK_API_KEY`；上传控件支持 `.pdf`、`.docx`、`.txt`、`.md` 并展示解析字符数及低文本警告。
    - 用 `st.status` 接入主线程 `progress_callback` 分阶段进度与总耗时；结果区新增来源多选、最低匹配分滑块、仅看完整 JD 筛选及一键导出按钮，每张推荐卡片以边框容器呈现 `匹配度 X/100` 与进度条；保留全量中/英双语支持。
- **涉及文件**：
  - `export_utils.py`（新增）
  - `app.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译与 Streamlit 无头健康检查通过；`tests/test_export_utils.py`（于 `CHG-007` 补齐）覆盖双语 Markdown 与 CSV 导出格式。

---

## CHG-007 — 建立离线自动化单元测试与流水线回归测试套件 (`tests/`)

- **提交类型**：`test(suite)`
- **变更原因**：
  1. 原仓库没有任何自动化测试，修改解析、原文校验、去重排序或抓取边界时缺少回归保障。
- **改前 vs 改后**：
  - **改前**：无 `tests/` 目录与测试脚本。
  - **改后**：新增 `tests/` 离线测试套件，无需外部 API Key 或网络请求即可完整回归核心链路：
    - `tests/conftest.py`：注入仓库根目录到 `sys.path`。
    - `tests/test_resume_parser.py`：验证 `.txt`（UTF-8/GB18030）、`.md`、`.docx`（段落+合并单元格表格）、低文本扫描 PDF 告警、加密 PDF 拦截及不支持格式报错。
    - `tests/test_grounding.py`：验证 PDF 换行、中英空格、全半角标点、Markdown 标记容错以及编造/空串/单字拒绝。
    - `tests/test_ncss_and_sources.py`：验证 24365 城市软降级、JD HTML 解析、地方站点别名、`public_url` 安全校验及 `postings_from_pages` 外链过滤。
    - `tests/test_recommendation_pipeline.py`：Mock 模型与接口，验证主线程进度回调、首轮 0 结果 1 步改词闭环、>12 岗位分批打分合并、跨来源去重与全局排序。
    - `tests/test_export_utils.py`：验证中/英双语 Markdown 报告与 UTF-8-SIG CSV 转义输出。
- **涉及文件**：
  - `tests/conftest.py`
  - `tests/test_resume_parser.py`
  - `tests/test_grounding.py`
  - `tests/test_ncss_and_sources.py`
  - `tests/test_recommendation_pipeline.py`
  - `tests/test_export_utils.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - `./.venv/bin/python -m py_compile *.py tests/*.py` 退出码 0；
  - `./.venv/bin/pytest -v` 实测 `18 passed`（0 failed, 0 errors）。

---

## CHG-008 — 修复 macOS Python 3.14 标准库 urllib SSL 根证书缺失并优化 24365 关键词粒度

- **提交类型**：`fix(net)`
- **变更原因**（Safari 实测反馈定位）：
  1. 在 Safari 实测 Case 1 时，`ChatOpenAI`（底层使用 `httpx` + `certifi`）成功生成了职业方向和查询词，但 `ncss_jobs.py`（24365）与 `deepseek_web.py`（国聘、地方公共招聘、企业招聘站）均使用标准库 `urllib.request`。在未运行 `Install Certificates.command` 的 macOS 官方 Python 3.14 环境下，标准库默认 `cafile=None`，导致所有 `urllib` 请求触发 `SSL: CERTIFICATE_VERIFY_FAILED` 并报错不可用/查询失败。
  2. 此外，模型生成的 `Python 后端`、`LLM Agent`、`FastAPI` 等带空格复合词在 24365 职位标题子串匹配中命中率偏低，而拆为 `Python`、`后端`、`大模型` 等核心词可稳定命中在招岗位。
- **改前 vs 改后**：
  - **改前**：`ncss_jobs.get` 与 `deepseek_web.request_tool` 直接调用 `urlopen` / `build_opener(NoRedirect())` 使用缺少根证书的默认 SSL 上下文，且不区分 TLS 证书故障提示；`SearchPlan` 容易输出带空格复合词。
  - **改后**：
    - 新增 `http_ssl.py`（`get_ssl_context`、`is_ssl_cert_error`）：保留 `SSL_CERT_FILE`/`SSL_CERT_DIR` 优先权，系统默认路径缺失时自动回退到 `certifi` 根证书（再兜底 `truststore`）。
    - `ncss_jobs.py` 与 `deepseek_web.py` 统一接入 `get_ssl_context()`（`deepseek_web` 保持 `NoRedirect` + `HTTPSHandler` 组合），并在 24365 遇到证书失败时给出明确 TLS 提示。
    - `job_recommendation.py` 优化 `SearchPlan` 提示词，优先生成适合中文招聘网站标题子串匹配的简短核心词。
    - 新增 `tests/test_http_ssl.py`（4 个单元测试）。
- **涉及文件**：
  - `http_ssl.py`（新增）
  - `ncss_jobs.py`
  - `deepseek_web.py`
  - `job_recommendation.py`
  - `tests/test_http_ssl.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - `./.venv/bin/python -m py_compile *.py tests/*.py` 退出码 `0`；
  - `./.venv/bin/pytest -v` 实测 `22 passed`（0 failed, 0 errors）；
  - 实时调用 `ncss_jobs.search_ncss_with_warnings(["Python"], ["上海"])` 返回 `4` 条在招职位（`failed=0`），`deepseek_web` TLS 握手正常完成（返回预期 `HTTP 401` 而非证书错误）。

---

## CHG-009 — 第二轮升级：新增防幻觉单岗深度诊断与简历定制引擎 (`job_coach.py`)

- **提交类型**：`feat(coach)`
- **变更原因**：
  1. 第一轮已完成“找得到、排得准、导得出”，但针对用户真正心仪的某个具体岗位，仍缺少 JD 逐条差距拆解、针对性简历改写、高频面试预演与沟通开场白生成等核心求职 Agent 辅导能力。
  2. 为避免全量岗位诊断浪费 Token，且坚守项目一贯的“防幻觉/原文可核验”底线，需要一套按需触发、带严格原文校验的独立诊断模块。
- **改前 vs 改后**：
  - **改前**：系统在给出岗位推荐列表与匹配理由后即结束，无单岗深度诊断与定制辅导能力。
  - **改后**：新增 `job_coach.py`，定义 `MatchedStrength`、`SkillGap`、`ResumeRewrite`、`InterviewQuestion`、`JobDiagnosis` 与 `DiagnosisResult`，提供 `diagnose_job(...)`：
    - 使用 `text_grounding.is_grounded` 逐条核验 `strengths[].resume_evidence`、`rewrites[].original_excerpt` 与 `interview_questions[].resume_evidence`，自动剔除未在简历原文出现的编造优势/改写条目，并在 `warnings` 中透明提示。
    - 缺失完整 JD 时自动降级并附带保守分析提示，严格禁止猜测未写明的任职要求。
- **涉及文件**：
  - `job_coach.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_job_coach.py`（于 `CHG-012` 补齐）验证完整诊断输出、编造条目拦截、PDF/空格容错校验与缺 JD 告警。

---

## CHG-010 — 新增单岗深度诊断报告 Markdown 导出 (`export_utils.py`)

- **提交类型**：`feat(export)`
- **变更原因**：
  1. 用户完成单岗深度诊断后，需要将优势/差距拆解、简历改写前后对比、定向面试题及中英文 HR 开场白保存或分享给朋友协同修改。
- **改前 vs 改后**：
  - **改前**：`export_utils.py` 仅支持导出岗位列表级的 `export_results_markdown` 与 `export_results_csv`。
  - **改后**：新增 `export_diagnosis_markdown(job, match, diagnosis_result, language="中文")`，支持中/英双语结构化输出目标岗位元信息、综合评估、核验提示、优势与差距、原文对照改写、面试题及中英开场白草稿。
- **涉及文件**：
  - `export_utils.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_export_utils.py`（于 `CHG-012` 补齐）覆盖单岗诊断报告双语导出格式。

---

## CHG-011 — 在 Streamlit 页面集成按需单岗深度诊断与简历定制交互面板

- **提交类型**：`feat(ui)`
- **变更原因**：
  1. 需要将 `job_coach.diagnose_job` 与 `export_diagnosis_markdown` 接入双语主界面，让用户只针对感兴趣的岗位按需生成深度诊断，同时避免筛选条变动导致按钮 key 冲突。
- **改前 vs 改后**：
  - **改前**：每张岗位卡片仅有「查看职位原文」与「职位描述」折叠区。
  - **改后**：
    - `app.py` 为每张推荐卡片增加基于 `(resume_id, job.url, job.title, job.company)` 哈希的稳定唯一按钮「深度诊断与简历定制」（已生成后显示「重新生成深度诊断」），结果缓存在 `st.session_state["job_diagnoses"]`。
    - 展开面板包含核验告警、总评及 4 个全量中/英双语标签页：`优势与差距`、`简历改写建议`（原文 vs 改写对比）、`定向面试题`、`HR 开场白与导出`（一键复制代码块 + Markdown 报告下载）。
    - 同步更新 `README.md` 功能概览。
- **涉及文件**：
  - `app.py`
  - `README.md`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译与 `AppTest.from_file('app.py')` 无异常检查（于 `CHG-012` 执行）。

---

## CHG-012 — 补齐单岗深度诊断与双语诊断报告导出的离线自动化测试

- **提交类型**：`test(coach)`
- **变更原因**：
  1. 为 `job_coach.py` 与新增的 `export_diagnosis_markdown` 建立防幻觉校验与格式导出回归保障。
- **改前 vs 改后**：
  - **改前**：单元测试覆盖第 1 轮共 22 个用例，尚未覆盖 `job_coach.py` 与 `export_diagnosis_markdown`。
  - **改后**：
    - 新增 `tests/test_job_coach.py`（3 个测试用例）：覆盖 Mock 模型完整诊断、编造优势/改写/面试引文的严格拦截与计数告警、缺 JD 保守提示及缺失 API 密钥校验。
    - 扩展 `tests/test_export_utils.py`：新增 `test_export_diagnosis_markdown_bilingual` 验证中/英文单岗诊断报告 Markdown 导出。
- **涉及文件**：
  - `tests/test_job_coach.py`（新增）
  - `tests/test_export_utils.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - `./.venv/bin/python -m py_compile *.py tests/*.py` 退出码 `0`；
  - `./.venv/bin/pytest -v` 实测 `26 passed`（0 failed, 0 errors）；
  - `AppTest.from_file('app.py')` 实测 0 异常，正常渲染主标题 `求职投递助手`。

---

## CHG-013 — 第三轮升级：透传 24365 薪资/学历/发布日期并接入官方招聘类型与学历筛选

- **提交类型**：`feat(ncss)`
- **变更原因**：
  1. 实测 24365 列表接口已返回 `lowMonthPay`/`highMonthPay`、`degreeName` 与 `publishDate`/`updateDate`，且支持官方 `jobType`（全职/实习/兼职）与 `degreeCode`（专科/本科/硕士/博士）筛选参数，但此前完全被丢弃。
- **改前 vs 改后**：
  - **改前**：`Posting` 仅保留标题、公司、地点、描述、链接、来源；24365 查询硬编码空 `jobType`/`degreeCode`。
  - **改后**：
    - `ncss_jobs.py` 扩展 `Posting`（新增 `salary`、`degree`、`published_at` 默认字段），新增 `JOB_TYPE_OPTIONS`、`DEGREE_OPTIONS`、`_format_salary` 与 `_format_epoch_ms`，并让 `search_ncss_with_warnings` / `search_ncss` 支持传入 `job_type` 与 `degree_code`。
    - `export_utils.py` 在 Markdown 报告与 CSV 导出（追加末尾 3 列，兼容既有列序）中同步保留薪资、学历与发布日期。
- **涉及文件**：
  - `ncss_jobs.py`
  - `export_utils.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译与既有单元测试回归通过；`tests/test_agent_v3.py`（于 `CHG-020` 补齐）覆盖薪资/时间格式化与参数透传。

---

## CHG-014 — 新增本地 SQLite 投递追踪看板与历史浏览持久化 (`tracker_store.py`)

- **提交类型**：`feat(tracker)`
- **变更原因**：
  1. 原有会话状态仅保存在内存 `st.session_state`，刷新页面后收藏与投递进度全部丢失；原仓库 `.gitignore` 早已预留 `*.db` 忽略规则。
- **改前 vs 改后**：
  - **改前**：无本地持久化存储，无法跨会话保存心仪岗位、投递状态或识别历史已看过岗位。
  - **改后**：基于 Python 标准库 `sqlite3` 新增 `tracker_store.py`（零新增三方依赖），提供短连接线程安全的 `TrackerStore`：
    - 维护 `saved_jobs` 与 `seen_jobs` 两张本地表（默认 `resume_job_tracker.db`）。
    - 支持收藏岗位、状态流转（`待投递`/`已投递`/`笔面试中`/`Offer`/`已归档`）、个人备注、保存单岗诊断 Markdown 报告、按状态筛选及历史浏览去重标记。
- **涉及文件**：
  - `tracker_store.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译与既有单元测试通过；`tests/test_tracker_store.py`（于 `CHG-020` 补齐）完整覆盖增删改查、状态筛选与历史浏览记录。

---

## CHG-015 — 新增预算受限的多步自主检索闭环、Agent 执行轨迹与双模型路由 (`agent_trace.py`)

- **提交类型**：`feat(agent)`
- **变更原因**：
  1. 此前仅在首轮 0 结果时改词重试 1 次，当首轮仅命中 1–2 条或局部城市过窄时不会进一步自主补救；同时界面缺少每一步 Agent 决策轨迹与模型调用次数/耗时统计。
  2. 检索初筛与单岗深度诊断对模型能力要求不同，需要支持分别指定模型（如初筛用 `deepseek-flash`，深度诊断用 `deepseek-chat` 或 `deepseek-reasoner`）。
- **改前 vs 改后**：
  - **改前**：固定 1 次 0 结果重试；单一模型环境变量；无执行轨迹或调用统计对象。
  - **改后**：
    - 新增 `agent_trace.py`（`TraceStep`、`UsageStats`、`RunTelemetry`），线程安全记录规划、多源检索、自主决策与打分每一步的决策原因、工具参数、返回摘要、耗时和模型调用次数。
    - `job_recommendation.py` 升级 `_fetch_ncss_with_refinement` 支持 `max_agent_steps`（1–3 步预算上限：Step 1 首轮检索 → Step 2 结果不足 3 条时自主调词补查 → Step 3 同城仍不足 3 条时自主扩围至全国并去重合并），新增 `_build_chat_model` 兼容 `reasoner` 模型参数。
    - `job_coach.py` 接入 `DEEPSEEK_COACH_MODEL` 与可选 `model_name`、`telemetry` 参数。
- **涉及文件**：
  - `agent_trace.py`（新增）
  - `job_recommendation.py`
  - `job_coach.py`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译与现有全部 26 个单元测试回归通过；`tests/test_agent_v3.py`（于 `CHG-020` 补齐）验证 3 步自主扩展与 `RunTelemetry` 轨迹记录。

---

## CHG-016 — 新增多岗位横向对比矩阵与限定上下文求职追问 (`job_compare_chat.py`)

- **提交类型**：`feat(agent)`
- **变更原因**：
  1. 推荐出多个高分岗位后，用户往往需要在 2–4 个候选之间权衡技术契合度、短板成本与投递优先级，并针对当前结果做连续追问。
- **改前 vs 改后**：
  - **改前**：只能逐张查看单岗卡片，缺少横向对比与多轮上下文问答能力。
  - **改后**：新增 `job_compare_chat.py`：
    - `compare_jobs`：校验 2–4 个岗位输入，输出总建议、投递优先级、各维度对比表与取舍要点，并复用 `is_grounded` 核验引用原文。
    - `answer_job_question`：严格将上下文限定为当前简历文本、推荐岗位与近期对话历史，禁止编造外部事实，并接入 `RunTelemetry` 调用统计。
- **涉及文件**：
  - `job_compare_chat.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_agent_v3.py`（于 `CHG-020` 补齐）验证横向对比原文校验与限定上下文多轮问答。

---

## CHG-017 — 新增定制版简历一键生成与导出 (`resume_tailor.py`)

- **提交类型**：`feat(tailor)`
- **变更原因**：
  1. 第二轮虽已给出原文对照的简历改写建议，但用户仍需手动回填到简历文件；直接让用户勾选采纳的真实改写条目并一键导出成品 `.docx`/`.md` 可显著缩短投递闭环。
- **改前 vs 改后**：
  - **改前**：仅展示改写建议文本，无自动回填与定制版文档导出。
  - **改后**：新增 `resume_tailor.py`，提供：
    - `apply_verified_rewrites`：支持精确子串及 PDF 换行/空白容错的单次精准替换，不修改未勾选段落。
    - `build_tailored_resume_markdown` 与 `build_tailored_resume_docx`：生成保留标题与列表结构的定制版 `.md` 与 `.docx` 字节流。
- **涉及文件**：
  - `resume_tailor.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译通过；`tests/test_agent_v3.py` 与 `evals/run_eval.py`（于 `CHG-019`/`CHG-020` 补齐）验证替换保真度与 `.docx` 往返解析。

---

## CHG-018 — 全面升级双语 Streamlit 主界面，集成第三轮全部 Agent 与看板能力

- **提交类型**：`feat(ui)`
- **变更原因**：
  1. 将 `CHG-013` ~ `CHG-017` 的底层能力统一融入双语交互界面，保持简洁结构并防止刷新丢状态或 `st.tabs` 内部控件冲突。
- **改前 vs 改后**：
  - **改前**：单页检索与单岗诊断视图，无 24365 筛选、无执行轨迹与调用统计、无持久化看板、无多岗对比与追问、无定制简历导出。
  - **改后**：
    - `app.py` 顶部拆分为「岗位检索与智能辅导」与「投递追踪看板」双标签页（未上传简历也可直接管理看板）。
    - 「API 与模型配置」支持分别切换初筛模型与深度诊断/对比模型；搜索区新增 24365 招聘类型、学历要求与 `1–3` 步自主纠错滑块。
    - 结果区新增「Agent 执行轨迹与调用统计」面板、历史已浏览去重筛选、卡片薪资/学历/发布日期展示、一键收藏到 SQLite、采纳改写后下载定制版 `.docx`/`.md` 简历、2–4 岗位横向对比矩阵及限定上下文对话追问表单。
    - 同步更新 `.env.example` 与 `README.md`。
- **涉及文件**：
  - `app.py`
  - `.env.example`
  - `README.md`
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 语法编译、`pytest` 与 `AppTest.from_file('app.py')` 零异常验证。

---

## CHG-019 — 新增 GitHub Actions CI 自动测试流水线与离线基准评测 (`evals/run_eval.py`)

- **提交类型**：`ci(eval)`
- **变更原因**：
  1. 多人协作时每次 Push / PR 需要自动化回归门禁，防止后续改坏解析、原文防幻觉校验或流水线契约。
- **改前 vs 改后**：
  - **改前**：仅靠本地手动执行 `pytest`，无仓库 CI 配置与固定离线评测基准。
  - **改后**：
    - 新增 `.github/workflows/ci.yml`，在 `push` 与 `pull_request` 时于 Python 3.14 自动执行 `py_compile`、`pytest -v` 与 `evals/run_eval.py`。
    - 新增 `evals/run_eval.py`，提供确定性离线基准评测（原文校验正反例精确率/召回率、多格式解析、Coach 防幻觉拦截与 `.docx` 定制简历往返保真度）。
- **涉及文件**：
  - `.github/workflows/ci.yml`（新增）
  - `evals/run_eval.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - 本地运行 `./.venv/bin/python evals/run_eval.py` 全部基准断言通过（退出码 `0`）。

---

## CHG-020 — 补齐第三轮全量离线单元测试与最终回归验证

- **提交类型**：`test(v3)`
- **变更原因**：
  1. 为 SQLite 看板、24365 新字段与筛选透传、3 步自主 Agent 闭环与轨迹统计、多岗对比、限定追问及定制简历导出建立自动化回归保障。
- **改前 vs 改后**：
  - **改前**：测试套件覆盖前两轮共 26 个用例，尚未覆盖第三轮新增模块。
  - **改后**：
    - 新增 `tests/test_tracker_store.py`：验证 SQLite 收藏、去重更新、状态流转筛选、删除及历史浏览记录。
    - 新增 `tests/test_agent_v3.py`（4 个测试）：覆盖 24365 薪资/时间戳格式化与 `jobType`/`degreeCode` 透传、3 步自主检索闭环与 `RunTelemetry` 轨迹、多岗对比防幻觉与限定上下文问答、定制版 `.md`/`.docx` 往返解析保真度。
- **涉及文件**：
  - `tests/test_tracker_store.py`（新增）
  - `tests/test_agent_v3.py`（新增）
  - `CHANGELOG.md`
  - `docs/CHANGE_LOG.md`
- **验证方式**：
  - `./.venv/bin/python -m py_compile *.py tests/*.py evals/*.py` 退出码 `0`；
  - `./.venv/bin/pytest -v` 实测 `31 passed`（0 failed, 0 errors）；
  - `./.venv/bin/python evals/run_eval.py` 实测全部基准通过（Grounding `12/12`, Multi-format parsing `3/3`, Coach blocked=`2`, DOCX round-trip=`OK`）；
  - `AppTest.from_file('app.py')` 实测 `0` 异常，正常渲染双标签页（`tabs: 2`）。
