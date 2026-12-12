# -*- coding: utf-8 -*-
"""Built-in DuckDuckGo web lookup (stdlib only)."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

_USER_AGENT = "Mozilla/5.0"
_FETCH_TIMEOUT = 18
_SNIPPET_LIMIT = 4500
_LITE_URL = "https://lite.duckduckgo.com/lite/"
_API_URL = "https://api.duckduckgo.com/"

_RECENCY = re.compile(
    r"\b("
    r"today|tonight|yesterday|this\s+week|this\s+month|right\s+now|currently|"
    r"latest|recent|newest|up[\s-]?to[\s-]?date|breaking|news|weather|forecast|"
    r"stock\s+price|exchange\s+rate|who\s+won|score|release\s+date|"
    r"20(2[4-9]|3[0-9])\b|"
    r"president|prime\s+minister|ceo\b"
    r")\b",
    re.IGNORECASE,
)

_LINK_RE = re.compile(
    r'<a[^>]*href="([^"]+)"[^>]*>([^<]{4,120})</a>',
    re.IGNORECASE,
)
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def needs_web_search(prompt: str) -> bool:
    text = (prompt or "").strip()
    if len(text) < 8:
        return False
    if _RECENCY.search(text):
        return True
    if "?" in text and any(w in text.lower() for w in ("when", "where", "how much", "price")):
        return True
    return False


def _decode_ddg_href(href: str) -> str:
    if not href:
        return ""
    if "uddg=" in href:
        parsed = urllib.parse.urlparse(href)
        qs = urllib.parse.parse_qs(parsed.query)
        return urllib.parse.unquote(qs.get("uddg", [""])[0])
    if href.startswith("//"):
        return "https:" + href
    return href


def duckduckgo_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    payload = urllib.parse.urlencode({"q": query}).encode("utf-8")
    req = urllib.request.Request(
        _LITE_URL,
        data=payload,
        headers={
            "User-Agent": _USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as resp:
        html = resp.read().decode("utf-8", "replace")

    seen: set[str] = set()
    results: list[dict[str, str]] = []
    for href, title in _LINK_RE.findall(html):
        url = _decode_ddg_href(href.strip())
        if not url.startswith("http"):
            continue
        if "duckduckgo.com" in url:
            continue
        key = url.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        clean_title = _TAG_RE.sub("", title).strip()
        snippet = fetch_page_text(url, limit=1200)
        results.append({"title": clean_title or url, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break

    if not results:
        instant = _instant_answer(query)
        if instant:
            results.append(instant)
    return results


def _instant_answer(query: str) -> dict[str, str] | None:
    url = _API_URL + "?" + urllib.parse.urlencode({
        "q": query, "format": "json", "no_redirect": "1", "no_html": "1",
    })
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": _USER_AGENT}),
            timeout=10,
        ) as resp:
            data = json.loads(resp.read().decode("utf-8", "replace"))
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
        return None
    text = (data.get("AbstractText") or "").strip()
    src = (data.get("AbstractURL") or "").strip()
    if not text:
        topics = data.get("RelatedTopics") or []
        for item in topics:
            if isinstance(item, dict) and item.get("Text"):
                text = str(item["Text"])
                src = str(item.get("FirstURL") or "")
                break
    if not text:
        return None
    return {"title": data.get("Heading") or "DuckDuckGo", "url": src or _API_URL, "snippet": text}


def fetch_page_text(url: str, limit: int = 2000) -> str:
    try:
        req = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
        with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as resp:
            raw = resp.read(180_000).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return ""
    text = _TAG_RE.sub(" ", raw)
    text = _WS_RE.sub(" ", text).strip()
    return text[:limit]


def format_web_context(results: list[dict[str, str]]) -> str:
    if not results:
        return ""
    lines = [
        "Web lookup (DuckDuckGo) — verify facts; cite sources when you use them.",
        "",
    ]
    for idx, item in enumerate(results, 1):
        lines.append(f"{idx}. {item.get('title', 'Result')}")
        lines.append(f"   URL: {item.get('url', '')}")
        snip = (item.get("snippet") or "").strip()
        if snip:
            lines.append(f"   Excerpt: {snip[:600]}")
        lines.append("")
    joined = "\n".join(lines)
    return joined[:_SNIPPET_LIMIT]


def lookup_for_prompt(prompt: str) -> tuple[bool, str]:
    if not needs_web_search(prompt):
        return False, ""
    try:
        results = duckduckgo_search(prompt, max_results=4)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return True, f"Web lookup failed ({exc}). Answer from general knowledge and say the lookup failed."
    context = format_web_context(results)
    if not context:
        return True, "Web lookup returned no usable results. Answer carefully and note uncertainty."
    return True, context