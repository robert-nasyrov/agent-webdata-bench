"""HTTP adapters for the H1 pilot.

Request shapes were written from vendor documentation and are NOT live-verified
yet. First live run must be one provider x one URL to check the response shape.
"""

from __future__ import annotations

import os
import re
from typing import Any

import httpx

DEFAULT_TIMEOUT = 60.0


class AdapterError(RuntimeError):
    def __init__(self, message: str, http_status: int | None = None) -> None:
        super().__init__(message)
        self.http_status = http_status


def _env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise AdapterError(f"missing env var {name}")
    return value


def _json(r: httpx.Response) -> dict[str, Any]:
    try:
        data = r.json()
    except Exception as exc:  # noqa: BLE001
        raise AdapterError(f"non-JSON response: {r.text[:200]!r}", r.status_code) from exc
    if not isinstance(data, dict):
        raise AdapterError(f"unexpected JSON type: {type(data).__name__}", r.status_code)
    return data


def html_to_markdown(html: str) -> str:
    if not html:
        return ""
    try:
        from markdownify import markdownify

        return markdownify(html, heading_style="ATX")
    except Exception:  # noqa: BLE001
        from bs4 import BeautifulSoup

        return BeautifulSoup(html, "html.parser").get_text("\n", strip=True)


def firecrawl(url: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[str, int, dict]:
    key = _env("FIRECRAWL_API_KEY")
    endpoint = os.environ.get("FIRECRAWL_SCRAPE_URL", "https://api.firecrawl.dev/v2/scrape")
    r = httpx.post(
        endpoint,
        headers={"Authorization": f"Bearer {key}"},
        # Firecrawl caches by default (maxAge default = 2 days). Force live fetch.
        json={"url": url, "formats": ["markdown"], "maxAge": 0},
        timeout=timeout,
    )
    data = _json(r)
    if r.status_code >= 400 or data.get("success") is False:
        raise AdapterError(str(data.get("error") or data)[:500], r.status_code)
    payload = data.get("data") or {}
    text = payload.get("markdown") or data.get("markdown") or ""
    if not text:
        raise AdapterError("empty markdown in Firecrawl response", r.status_code)
    return text, r.status_code, {
        "output": "markdown",
        "cached": data.get("cached"),
        "cache_bypass": True,
        "maxAge": 0,
        "endpoint": endpoint,
    }


def jina(url: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[str, int, dict]:
    base = os.environ.get("JINA_READER_BASE", "https://r.jina.ai").rstrip("/")
    headers = {"Accept": "text/plain", "X-No-Cache": "true"}
    key = os.environ.get("JINA_API_KEY", "").strip()
    if key:
        headers["Authorization"] = f"Bearer {key}"
    r = httpx.get(f"{base}/{url}", headers=headers, timeout=timeout, follow_redirects=True)
    if r.status_code >= 400:
        raise AdapterError(r.text[:500], r.status_code)
    raw = r.text
    header, sep, body = raw.partition("Markdown Content:")
    text = body.lstrip("\r\n ") if sep else raw
    if not text.strip():
        raise AdapterError("empty Jina response", r.status_code)
    meta: dict = {"output": "markdown", "auth": bool(key), "cache_bypass": True}
    if sep:
        # Keep the service header out of the measured text: it contains the
        # target URL (which made short anchors like "Jewelry" trivially match).
        meta["jina_header"] = header.strip()
        for line in header.splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip().lower().replace(" ", "_")
            if k in {"title", "url_source", "published_time", "final_url"}:
                meta[k] = v.strip()
    return text, r.status_code, meta


def tavily(url: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[str, int, dict]:
    key = _env("TAVILY_API_KEY")
    r = httpx.post(
        "https://api.tavily.com/extract",
        headers={"Authorization": f"Bearer {key}"},
        json={"urls": [url], "extract_depth": "basic"},
        timeout=timeout,
    )
    data = _json(r)
    if r.status_code >= 400:
        raise AdapterError(str(data)[:500], r.status_code)
    results = data.get("results") or []
    if not results:
        raise AdapterError(f"no results; failed={str(data.get('failed_results'))[:300]}", r.status_code)
    first = results[0] or {}
    text = first.get("raw_content") or first.get("content") or ""
    if not text:
        raise AdapterError("empty Tavily content", r.status_code)
    return text, r.status_code, {"output": "markdown"}


def exa(url: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[str, int, dict]:
    key = _env("EXA_API_KEY")
    max_age_hours = int(os.environ.get("EXA_MAX_AGE_HOURS", "0"))
    r = httpx.post(
        "https://api.exa.ai/contents",
        headers={"x-api-key": key},
        # livecrawl is deprecated; maxAgeHours=0 forces a fresh fetch (60s server window).
        json={"urls": [url], "text": True, "maxAgeHours": max_age_hours},
        timeout=timeout,
    )
    data = _json(r)
    if r.status_code >= 400:
        raise AdapterError(str(data)[:500], r.status_code)
    results = data.get("results") or []
    if not results:
        raise AdapterError("no results from Exa", r.status_code)
    first = results[0] or {}
    text = first.get("text") or ""
    if not text:
        raise AdapterError("empty Exa text", r.status_code)
    statuses = data.get("statuses") or []
    meta: dict[str, Any] = {"output": "markdown", "maxAgeHours": max_age_hours}
    if statuses and isinstance(statuses[0], dict):
        meta["exa_status"] = statuses[0]
    return text, r.status_code, meta


def oxylabs(url: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[str, int, dict]:
    key = _env("OXYLABS_WEB_API_KEY")
    r = httpx.post(
        "https://webapi.oxylabs.io/v1/scrape",
        headers={"Authorization": f"Bearer {key}"},
        json={"url": url, "output": ["markdown"], "run_js": True},
        timeout=timeout,
    )
    data = _json(r)
    if r.status_code >= 400:
        raise AdapterError(str(data)[:500], r.status_code)
    results = data.get("results") or []
    if not results:
        raise AdapterError("no results from Oxylabs", r.status_code)
    text = (results[0] or {}).get("markdown") or ""
    if not text:
        raise AdapterError("empty Oxylabs markdown", r.status_code)
    return text, r.status_code, {"output": "markdown", "run_js": True}


def scraperapi(url: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[str, int, dict]:
    key = _env("SCRAPERAPI_API_KEY")
    try:
        r = httpx.get(
            "https://api.scraperapi.com/",
            # JS rendering + native markdown, both documented by ScraperAPI.
            params={"api_key": key, "url": url, "render": "true", "output_format": "markdown"},
            timeout=timeout,
            follow_redirects=True,
        )
    except httpx.HTTPError as exc:
        safe_msg = re.sub(r"api_key=[^&\s]+", "api_key=***", str(exc))
        raise AdapterError(f"{type(exc).__name__}: {safe_msg}", None) from exc
    if r.status_code >= 400:
        safe_body = re.sub(r"api_key=[^&\s]+", "api_key=***", r.text[:500])
        raise AdapterError(safe_body, r.status_code)
    text = r.text
    if not text.strip():
        raise AdapterError("empty ScraperAPI response", r.status_code)
    return text, r.status_code, {"output": "markdown", "render": True}


ADAPTERS = {
    "firecrawl": firecrawl,
    "jina": jina,
    "tavily": tavily,
    "exa": exa,
    "oxylabs": oxylabs,
    "scraperapi": scraperapi,
}
