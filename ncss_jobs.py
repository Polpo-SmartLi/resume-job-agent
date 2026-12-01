"""Read public listings and descriptions from the 24365 job board."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import lru_cache
from html.parser import HTMLParser
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = "https://www.ncss.cn"
JOB_INDEX = f"{BASE}/student/jobs/index.html"
LIST_PATH = "/student/jobs/jobslist/ajax/"
LIST_DEFAULTS = dict.fromkeys((
    "jobType", "areaCode", "jobName", "monthPay", "industrySectors",
    "property", "categoryCode", "memberLevel", "recruitType", "sortType",
    "keyUnits", "degreeCode", "sourcesName", "sourcesType",
), "")


@dataclass(frozen=True)
class Posting:
    title: str
    company: str
    location: str
    description: str
    url: str
    source: str = "24365"


def get(path, params=None):
    url = BASE + path
    if params:
        url += "?" + urlencode(params)
    request = Request(url, headers={
        "X-Requested-With": "XMLHttpRequest",
        "Accept": "application/json, text/html",
        "Referer": JOB_INDEX,
    })
    with urlopen(request, timeout=10) as response:
        return response.read(2_000_000).decode("utf-8-sig")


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


def resolve_area(cities):
    if not cities:
        return ""
    try:
        codes = area_codes()
    except (OSError, ValueError) as error:
        raise RuntimeError("24365 的地区字典暂时无法读取，请稍后重试。") from error
    for city in cities:
        for name in (city, city.removesuffix("市"), city + "市"):
            if name in codes:
                return codes[name]
    raise RuntimeError("24365 地区筛选中找不到这个城市，请使用平台上的中文城市名称。")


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
    return Posting(title, row["recName"], row["areaCodeName"], description, BASE + path)


def search_ncss(keywords, cities):
    area = resolve_area(cities)
    groups = []
    failures = 0
    for term in keywords:
        try:
            params = {**LIST_DEFAULTS, "jobName": term, "areaCode": area, "offset": "1", "limit": "10"}
            payload = json.loads(get(LIST_PATH, params))
            if payload.get("flag") is not True or not isinstance(payload.get("data", {}).get("list"), list):
                raise ValueError("Invalid 24365 listing response")
            groups.append(payload["data"]["list"])
        except (OSError, ValueError, AttributeError):
            failures += 1
    if not groups:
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
        return list(pool.map(read_posting, list(rows.values())[:20])), failures
