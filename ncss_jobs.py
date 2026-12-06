"""Read public listings and descriptions from the 24365 job board."""

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from http_ssl import get_ssl_context, is_ssl_cert_error

BASE = "https://www.ncss.cn"
JOB_INDEX = f"{BASE}/student/jobs/index.html"
LIST_PATH = "/student/jobs/jobslist/ajax/"
USER_AGENT = "Mozilla/5.0 (compatible; ResumeJobAgent/1.0)"
_RETRY_STATUS_CODES = {429, 500, 502, 503, 504}
LIST_DEFAULTS = dict.fromkeys((
    "jobType", "areaCode", "jobName", "monthPay", "industrySectors",
    "property", "categoryCode", "memberLevel", "recruitType", "sortType",
    "keyUnits", "degreeCode", "sourcesName", "sourcesType",
), "")
JOB_TYPE_OPTIONS = (
    ("", "全部类型"),
    ("01", "全职"),
    ("03", "实习"),
    ("02", "兼职"),
)
DEGREE_OPTIONS = (
    ("", "学历不限"),
    ("41", "专科及以上"),
    ("31", "本科及以上"),
    ("11", "硕士及以上"),
    ("01", "博士及以上"),
)
_CN_TZ = timezone(timedelta(hours=8))


@dataclass(frozen=True)
class Posting:
    title: str
    company: str
    location: str
    description: str
    url: str
    source: str = "24365"
    salary: str = ""
    degree: str = ""
    published_at: str = ""


def _fmt_k(value):
    try:
        num = float(value)
    except (TypeError, ValueError):
        return ""
    if num <= 0:
        return ""
    return str(int(num)) if num.is_integer() else f"{num:.1f}"


def _format_salary(low, high):
    low_str = _fmt_k(low)
    high_str = _fmt_k(high)
    if low_str and high_str:
        return f"{low_str}K/月" if low_str == high_str else f"{low_str}K-{high_str}K/月"
    if low_str:
        return f"{low_str}K+/月"
    if high_str:
        return f"{high_str}K以下/月"
    return ""


def _format_epoch_ms(ms):
    if ms is None or isinstance(ms, bool):
        return ""
    try:
        ts = float(ms) / 1000.0
        if ts <= 0:
            return ""
        return datetime.fromtimestamp(ts, tz=_CN_TZ).strftime("%Y-%m-%d")
    except (TypeError, ValueError, OverflowError, OSError):
        return ""


def get(path, params=None, retries=2):
    url = BASE + path
    if params:
        url += "?" + urlencode(params)
    request = Request(url, headers={
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/html",
        "Referer": JOB_INDEX,
        "User-Agent": USER_AGENT,
    })
    for attempt in range(retries + 1):
        try:
            with urlopen(request, timeout=10, context=get_ssl_context()) as response:
                return response.read(2_000_000).decode("utf-8-sig")
        except HTTPError as error:
            if error.code in _RETRY_STATUS_CODES and attempt < retries:
                time.sleep(0.4 * (2 ** attempt))
                continue
            raise
        except (URLError, TimeoutError):
            if attempt < retries:
                time.sleep(0.4 * (2 ** attempt))
                continue
            raise


@lru_cache(maxsize=1)
def area_codes():
    data = json.loads(get("/student/code", {"type": "areacodejc"}))
    if not isinstance(data, list):
        raise ValueError("24365 area dictionary unavailable")
    return {
        item["name"].strip(): item["value"]
        for item in data if isinstance(item, dict)
        and isinstance(item.get("name"), str) and isinstance(item.get("value"), str)
        and re.fullmatch(r"\d{6}", item["value"])
    }


def _match_area_code(cities, codes):
    folded_codes = {name.casefold(): code for name, code in codes.items()}
    for raw_city in cities:
        city = raw_city.strip()
        if not city:
            continue
        candidates = (
            city,
            city.removesuffix("市"),
            city.removesuffix("省"),
            city + "市",
        )
        for name in candidates:
            if name in codes:
                return codes[name]
            matched = folded_codes.get(name.casefold())
            if matched:
                return matched
    return ""


def resolve_area(cities):
    if not cities:
        return ""
    try:
        codes = area_codes()
    except (OSError, ValueError) as error:
        raise RuntimeError("24365 的地区字典暂时无法读取，请稍后重试。") from error
    matched = _match_area_code(cities, codes)
    if matched:
        return matched
    raise RuntimeError("24365 地区筛选中找不到这个城市，请使用平台上的中文城市名称。")


def resolve_area_optional(cities):
    """Resolve a 24365 area code, falling back softly to all cities with a warning."""
    if not cities:
        return "", ""
    try:
        codes = area_codes()
    except (OSError, ValueError):
        return "", "24365 的地区字典暂时无法读取，本次已按不限城市检索 24365 职位。"
    matched = _match_area_code(cities, codes)
    if matched:
        return matched, ""
    display_city = next((city.strip() for city in cities if city.strip()), "")
    return "", f"24365 地区筛选未匹配到「{display_city}」，本次已按不限城市检索 24365 职位。"


class JobDescription(HTMLParser):
    def __init__(self):
        super().__init__()
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "div":
            if self.depth or "mainContent-geshi" in (dict(attrs).get("class") or "").split():
                self.depth += 1
        if self.depth and tag in {"p", "li", "div", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.depth and tag == "div":
            self.depth -= 1

    def handle_data(self, data):
        if self.depth:
            self.parts.append(data)


def read_posting(row):
    job_id = row["jobId"]
    path = f"/student/jobs/{job_id}/detail.html"
    parser = JobDescription()
    try:
        parser.feed(get(path))
        parser.close()
    except (OSError, ValueError):
        pass
    title = row["jobName"]
    description = "\n".join(line.strip() for line in "".join(parser.parts).splitlines() if line.strip())
    if description == title.strip():
        description = ""
    salary = _format_salary(row.get("lowMonthPay"), row.get("highMonthPay"))
    degree = str(row.get("degreeName") or "").strip()
    published_at = _format_epoch_ms(row.get("publishDate") or row.get("updateDate"))
    return Posting(
        title,
        row["recName"],
        row["areaCodeName"],
        description,
        BASE + path,
        salary=salary,
        degree=degree,
        published_at=published_at,
    )


def search_ncss_with_warnings(keywords, cities, *, job_type="", degree_code=""):
    area, area_warning = resolve_area_optional(cities)
    warnings = [area_warning] if area_warning else []
    groups = []
    failures = 0
    last_error = None
    for term in keywords:
        try:
            params = {
                **LIST_DEFAULTS,
                "jobName": term,
                "areaCode": area,
                "jobType": job_type or "",
                "degreeCode": degree_code or "",
                "offset": "1",
                "limit": "10",
            }
            payload = json.loads(get(LIST_PATH, params))
            if payload.get("flag") is not True or not isinstance(payload.get("data", {}).get("list"), list):
                raise ValueError("Invalid 24365 listing response")
            groups.append(payload["data"]["list"])
        except (OSError, ValueError, AttributeError) as error:
            last_error = error
            failures += 1
    if not groups:
        if is_ssl_cert_error(last_error):
            raise RuntimeError("24365 职位接口 TLS/SSL 证书校验失败，请检查本机根证书或代理配置。")
        raise RuntimeError("24365 职位接口暂时不可用，请稍后重试。")

    # Keep each search direction represented before fetching details.
    rows = {}
    for index in range(max(map(len, groups), default=0)):
        for group in groups:
            if index >= len(group):
                continue
            row = group[index]
            if not isinstance(row, dict):
                continue
            job_id = row.get("jobId")
            if not isinstance(job_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
                continue
            if not all(isinstance(row.get(field), str) for field in ("jobName", "recName", "areaCodeName")):
                continue
            rows.setdefault(job_id, row)
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(read_posting, list(rows.values())[:20])), failures, warnings


def search_ncss(keywords, cities, *, job_type="", degree_code=""):
    postings, failures, _ = search_ncss_with_warnings(
        keywords, cities, job_type=job_type, degree_code=degree_code
    )
    return postings, failures
