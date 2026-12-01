"""Search public pages from additional recruitment platforms."""

from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from company_jobs import postings_from_pages, public_url
from deepseek_web import fetch_markdown, search_companies

NATIONAL_SOURCE = ("国聘", "iguopin.com")
REGIONAL_SOURCES = (
    (("北京", "Beijing"), ("北京公共就业", "fuwu.rsj.beijing.gov.cn")),
    (("上海", "Shanghai"), ("乐业上海", "jobs.rsj.sh.gov.cn")),
    (("广东", "深圳", "广州", "东莞", "佛山", "珠海", "惠州", "Guangdong", "Shenzhen", "Guangzhou"), ("广东公共招聘", "ggfw.hrss.gd.gov.cn")),
    (("浙江", "杭州", "宁波", "温州", "嘉兴", "绍兴", "金华", "Zhejiang", "Hangzhou", "Ningbo"), ("浙江人才网", "zjrc.com")),
    (("江苏", "南京", "苏州", "无锡", "常州", "南通", "Jiangsu", "Nanjing", "Suzhou"), ("江苏公共就业", "jshrss.jiangsu.gov.cn")),
)


def regional_source(cities):
    names = {city.strip().casefold().removesuffix("市").removesuffix("省") for city in cities}
    for aliases, source in REGIONAL_SOURCES:
        if names.intersection(alias.casefold() for alias in aliases):
            return source
    return None


def search_platform(source, roles, cities, key, extract):
    name, domain = source
    location = cities[0] if cities else ""
    urls = {}
    failed = 0
    for role in roles[:2]:
        query = f"site:{domain} {location} {role} 职位 招聘"
        try:
            hits = search_companies(query, key)
        except (OSError, ValueError):
            failed += 1
            continue
        for hit in hits:
            url = public_url(hit["url"])
            if not url:
                continue
            parts = urlsplit(url)
            if parts.hostname != domain and not parts.hostname.endswith("." + domain):
                continue
            if source == NATIONAL_SOURCE and parts.path.rstrip("/") != "/job/detail":
                continue
            urls.setdefault(url, None)

    def read(url):
        try:
            return "", url, fetch_markdown(url, key)
        except (OSError, ValueError):
            return "", url, ""

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = [page for page in pool.map(read, list(urls)[:4]) if page[2]]
    if not pages:
        note = "未读到可用职位页面" if urls else "本次未找到可读取的职位链接"
        if failed:
            note += f"（{failed} 组查询失败）"
        return [], f"{name}：{note}。"

    postings, malformed = postings_from_pages(pages, extract(pages), cities, name, 4)
    notices = []
    if not postings:
        notices.append("未提取到符合条件且可核对的职位")
    if malformed:
        notices.append(f"跳过 {malformed} 条格式异常记录")
    if failed:
        notices.append(f"{failed} 组查询失败")
    return postings, f"{name}：{'；'.join(notices)}。" if notices else ""
