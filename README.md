# 求职岗位推荐助手

基于 Streamlit、LangChain 和 DeepSeek 的本地求职分析与岗位推荐助手。上传 `.pdf`、`.docx`、`.txt` 或 `.md` 简历后，可以识别职业方向、按简历查询 24365 职位，并按需补查国聘、地方公共招聘和企业招聘站。所有推荐结果均附带可核验的简历原文依据、匹配度评分及原始职位链接。

## 功能概览

- **多格式简历解析**：支持 `.pdf`（含低文本/扫描件提醒）、`.docx`（正文段落 + 表格）、`.txt` 与 `.md`。
- **格式容错原文校验**：保留严格防幻觉底线，同时容忍 PDF 换行、中英空格及 Markdown 标记差异。
- **并行检索与轻量 Agent 纠错**：多招聘源并行抓取；24365 地区未命中时软降级提示；首轮 0 结果时自动调整查询词重试 1 次。
- **分批打分与全局排序**：分批调用模型防止超长 JD 列表超时，跨平台去重并按匹配分全局排序。
- **实时进度与结果导出**：分阶段实时展示检索耗时与状态，支持来源/评分/JD 完整性筛选，并支持一键导出 Markdown 与 CSV（UTF-8-SIG）。
- **单岗深度诊断与简历定制**：按需对选中岗位生成防幻觉优势/差距拆解、原文对照简历改写建议、定向面试预演题及双语 HR 开场白，并支持导出诊断报告。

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

打开 [本地页面](http://localhost:8502)，上传简历后即可在「API 配置」中确认环境变量或输入临时会话密钥，然后点击「搜索在招岗位」。

> 说明：点击搜索会将提取的简历文字发送给 DeepSeek 模型。网页输入的密钥仅保留在当前会话。企业招聘站、国聘和地方补查取决于公开网页的可读性，岗位实际状态以原发布页面为准。

## 运行测试

```bash
./.venv/bin/python -m pip install -r requirements-dev.txt
./.venv/bin/pytest -v
```

## 变更记录

- 概览日志见 [CHANGELOG.md](CHANGELOG.md)
- 详细改动台账（含原因、前后对比与验证结果）见 [docs/CHANGE_LOG.md](docs/CHANGE_LOG.md)
