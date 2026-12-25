# 求职岗位推荐助手

基于 Streamlit、LangChain 和 DeepSeek 的本地应用。上传 PDF 简历后，可以查看职业方向、按简历查询 24365 职位，并按需补查国聘、地方公共招聘和企业招聘站。推荐结果附简历依据及原始职位链接，申请在原发布页面完成。

<p align="center">
  <a href="https://zou-zhongyuan.github.io/watch/resume-job-agent/">
    <picture>
      <source media="(prefers-reduced-motion: reduce)" srcset="./docs/film/poster.jpg">
      <img src="./docs/film/preview.webp" alt="求职岗位推荐助手 · 从 PDF 简历出发，找到岗位依据和原始申请页。 点击观看有声版。" width="800">
    </picture>
  </a>
  <br>
  <a href="https://zou-zhongyuan.github.io/watch/resume-job-agent/"><strong>▶ 播放求职岗位推荐助手宣传片 · 00:23</strong></a> &nbsp;·&nbsp; <a href="https://raw.githubusercontent.com/Polpo-SmartLi/resume-job-agent/main/docs/film/resume-job-agent.mp4">高清 MP4</a>
</p>

## Windows 快速启动

在项目根目录运行以下命令。项目使用 Python 3.14 验证。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py --server.port 8502
```

打开 [本地页面](http://localhost:8502)，上传 PDF、展开「API 配置」，保存 DeepSeek 官方 API 密钥，再点击「搜索在招岗位」。也可以通过环境变量 `DEEPSEEK_API_KEY` 配置。

点击搜索会将提取的简历文字交给 DeepSeek。网页密钥只保留在当前会话。企业招聘站、国聘和地方补查取决于公开网页的可读性，岗位状态以发布页面为准。
