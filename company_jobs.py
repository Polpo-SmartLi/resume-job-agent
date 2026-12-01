import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlsplit, urlunsplit

from pydantic import BaseModel, Field, ValidationError

from deepseek_web import fetch_markdown, search_companies
from ncss_jobs import Posting


class CompanyShortlist(BaseModel):
    local_employers: list[object] | str | None = None
    large_employers: list[object] | str | None = None


class CareerSiteSelection(BaseModel):
    result_numbers: list[int] = Field(max_length=8)


class CompanyJob(BaseModel):
    page_number: int
    company: str
    title: str
    location: str = ""
    description: str
    link: str = ""


class CompanyJobs(BaseModel):
    jobs: list[object]


def public_url(url):
    try:
        parts = urlsplit(url)
        if parts.scheme == "https" and parts.hostname and not parts.username and not parts.password and parts.port in (None, 443):
            return urlunsplit((*parts[:4], ""))
    except ValueError:
        pass
    return None


def ground(text, original):
    compact = " ".join(text.split())
    return bool(compact and compact.casefold() in " ".join(original.split()).casefold())


def search_company_jobs(companies, roles, cities, key, select_sites, extract):
    location = cities[0] if cities else ""
    results = []
    for company in companies:
        try:
            hits = search_companies(f"{company} {location} 官方招聘 社会招聘 加入我们", key)
        except (OSError, ValueError):
            continue
        for hit in hits[:5]:
            url = public_url(hit["url"])
            if url and urlsplit(url).hostname not in {"ncss.cn", "www.ncss.cn"}:
                summary = " ".join(str(hit.get(field) or "")[:280] for field in ("title", "snippet"))
                results.append((company, url, summary))

    selected = {}
    if results:
        for number in select_sites(results).result_numbers:
            if 1 <= number <= len(results):
                company, url, _ = results[number - 1]
                entries = selected.setdefault(company, [])
                if url not in entries and len(entries) < (2 if cities else 1):
                    entries.append(url)
    visits = [(company, tuple(selected.get(company, []))) for company in companies]
    if not selected:
        return [], visits, "未从这些公司的搜索结果中确认可访问的招聘入口。"

    targets = {}
    for company, entries in selected.items():
        for entry in entries:
            targets.setdefault(entry, company)
    for company, entries in selected.items():
        for entry in entries:
            parts = urlsplit(entry)
            host = parts.hostname
            path_prefix = parts.path.rstrip("/")
            # 泛用招聘平台保留入口路径边界，避免读取其他租户的职位。
            shared_host = host in {
                "job-boards.greenhouse.io", "boards.greenhouse.io", "jobs.lever.co",
                "jobs.smartrecruiters.com", "jobs.ashbyhq.com", "jobs.workable.com",
            }
            for role in roles[:2]:
                query = f"site:{host} {company} {location} {role} 职位"
                try:
                    hits = search_companies(query, key)
                except (OSError, ValueError):
                    continue
                for hit in hits:
                    url = public_url(hit["url"])
                    if not url or url in targets:
                        continue
                    target = urlsplit(url)
                    if target.hostname != host or (
                        shared_host and path_prefix and not target.path.startswith(path_prefix + "/")
                    ):
                        continue
                    targets[url] = company
                    break

    entry_urls = {entry for entries in selected.values() for entry in entries}
    ordered_targets = sorted(targets.items(), key=lambda item: item[0] in entry_urls)

    def read(item):
        url, company = item
        try:
            return company, url, fetch_markdown(url, key)
        except (OSError, ValueError):
            return company, url, ""

    with ThreadPoolExecutor(max_workers=4) as pool:
        pages = [page for page in pool.map(read, ordered_targets[:12]) if page[2]]
    if not pages:
        return [], visits, "找到了招聘入口，但未能读取职位页面。"

    postings, malformed = postings_from_pages(pages, extract(pages), cities, "企业招聘页待核实", 6)
    warning = f"企业岗位提取跳过 {malformed} 条格式不完整的记录。" if malformed else ""
    if not postings and not warning:
        warning = "已读取企业招聘网页，但未提取到可核对的目标城市职位。"
    return postings, visits, warning


def postings_from_pages(pages, extracted, cities, source, limit):
    unique = {}
    malformed = 0
    for raw_item in extracted.jobs[:24]:
        try:
            item = CompanyJob.model_validate(raw_item, from_attributes=True)
        except ValidationError:
            malformed += 1
            continue
        if not 1 <= item.page_number <= len(pages):
            continue
        company, page_url, content = pages[item.page_number - 1]
        if company and not (ground(company, item.company) or ground(item.company, company)):
            continue
        if not all(ground(value, content) for value in (item.company, item.title, item.description)):
            continue
        if cities and (not ground(item.location, content) or not any(city.casefold() in item.location.casefold() for city in cities)):
            continue
        if item.location and not ground(item.location, content):
            continue
        links = {public_url(urljoin(page_url, href)) for href in re.findall(r"\]\(([^\s)]+)\)", content)}
        url = public_url(urljoin(page_url, item.link)) if item.link.strip() else page_url
        if not url or (url != page_url and url not in links):
            continue
        if not company and urlsplit(url).hostname != urlsplit(page_url).hostname:
            continue
        identity = (item.company.strip().casefold(), item.title.strip().casefold(), item.location.strip().casefold())
        unique.setdefault(identity, Posting(item.title, item.company, item.location, item.description, url, source))
    return list(unique.values())[:limit], malformed
