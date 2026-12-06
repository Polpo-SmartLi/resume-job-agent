# 求职岗位推荐助手

基于 Streamlit、LangChain 和 DeepSeek 的本地求职分析与岗位推荐助手。上传 `.pdf`、`.docx`、`.txt` 或 `.md` 简历后，可以识别职业方向、按简历与筛选条件查询 24365 职位，并按需补查国聘、地方公共招聘和企业招聘站；支持单岗深度诊断、定制简历导出、多岗位横向对比、基于当前结果的追问以及本地 SQLite 投递追踪看板。

## 功能概览

- **多格式简历解析**：支持 `.pdf`（含低文本/扫描件提醒）、`.docx`（正文段落 + 表格）、`.txt` 与 `.md`。
- **格式容错原文校验**：保留严格防幻觉底线，同时容忍 PDF 换行、中英空格及 Markdown 标记差异。
- **预算受限的多步 Agent 检索与执行轨迹**：支持 24365 官方招聘类型/学历筛选及薪资/发布日期展示；多招聘源并行抓取；支持 1–3 步自主改词/扩围闭环，并在「Agent 执行轨迹」面板展示决策、工具与耗时。
- **分批打分与全局排序**：分批调用模型防止超长 JD 列表超时，跨平台去重并按匹配分全局排序。
- **单岗深度诊断与定制简历导出**：按需生成 JD 差距拆解、原文对照改写、定向面试题与双语 HR 开场白，并支持勾选采纳改写后一键生成定制版 `.docx` / `.md` 简历。
- **横向对比、限定追问与 SQLite 投递看板**：支持 2–4 个岗位横向对比、严格限定当前上下文的对话追问，以及本地 SQLite（`resume_job_tracker.db`）收藏、状态追踪与历史已看去重。

## 快速启动

项目使用 Python 3.14 验证。

### macOS / Linux

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
cp .env.example .env  # 可选：在 .env 中填写 DEEPSEEK_API_KEY
./.venv/bin/python -m streamlit run app.py --server.port 8502
```

### Windows (PowerShell)

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env  # 可选：在 .env 中填写 DEEPSEEK_API_KEY
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

打开 [本地页面](http://localhost:8502)，上传简历后即可在「API 配置」中确认环境变量或输入临时会话密钥，选择模型与条件后点击「搜索在招岗位」。

> 说明：点击搜索或诊断会将提取的简历文字发送给 DeepSeek 模型。网页输入的密钥仅保留在当前会话。企业招聘站、国聘和地方补查取决于公开网页的可读性，岗位实际状态以原发布页面为准。

## 运行测试与离线基准评测

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/pytest -v
./.venv/bin/python evals/run_eval.py
```

## 变更记录

- 概览日志见 [CHANGELOG.md](CHANGELOG.md)
- 详细改动台账（含原因、前后对比与验证结果）见 [docs/CHANGE_LOG.md](docs/CHANGE_LOG.md)
