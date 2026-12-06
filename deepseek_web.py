"""DeepSeek Search and Fetch client for public recruitment pages."""

import json
import time
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

from http_ssl import get_ssl_context


API_BASE = "https://api.deepseek.com/v1/tools"
_RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_tool(tool, fields, key, retries=2):
    request = Request(
        f"{API_BASE}/{tool}",
        data=json.dumps(fields, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    opener = build_opener(NoRedirect(), HTTPSHandler(context=get_ssl_context()))
    for attempt in range(retries + 1):
        try:
            with opener.open(request, timeout=12) as response:
                payload = json.load(response)
            break
        except HTTPError as error:
            if error.code in _RETRY_STATUS_CODES and attempt < retries:
                time.sleep(0.5 * (2 ** attempt))
                continue
            raise
        except (URLError, TimeoutError):
            if attempt < retries:
                time.sleep(0.5 * (2 ** attempt))
                continue
            raise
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
