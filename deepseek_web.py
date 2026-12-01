"""DeepSeek Search and Fetch client for public recruitment pages."""

import json
from urllib.request import HTTPRedirectHandler, Request, build_opener


API_BASE = "https://api.deepseek.com/v1/tools"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_tool(tool, fields, key):
    request = Request(
        f"{API_BASE}/{tool}",
        data=json.dumps(fields, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        payload = json.load(response)
    if not isinstance(payload, dict):
        raise ValueError("Invalid response from DeepSeek")
    return payload


def search_companies(query, key):
    payload = request_tool("search", {"query": query[:128], "count": 8}, key)
    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError("Missing DeepSeek search results")
    return [
        item for item in results
        if isinstance(item, dict) and isinstance(item.get("url"), str)
    ]


def fetch_markdown(url, key):
    payload = request_tool("fetch", {"url": url}, key)
    content = payload.get("content")
    return content[:9000] if isinstance(content, str) else ""
