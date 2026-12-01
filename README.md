# 求职岗位推荐助手

基于 Streamlit、LangChain 和 DeepSeek 的本地应用。上传 PDF 简历后，可以查看职业方向、按简历查询 24365 职位，并按需补查国聘、地方公共招聘和企业招聘站。推荐结果附简历依据及原始职位链接，申请在原发布页面完成。

## Windows 快速启动

在项目根目录运行以下命令。项目使用 Python 3.14 验证。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

打开 [本地页面](http://localhost:8502)，上传 PDF、展开「API 配置」，保存 DeepSeek 官方 API 密钥，再点击「搜索在招岗位」。也可以通过环境变量 `DEEPSEEK_API_KEY` 配置。

点击搜索会将提取的简历文字交给 DeepSeek。网页密钥只保留在当前会话。企业招聘站、国聘和地方补查取决于公开网页的可读性，岗位状态以发布页面为准。
