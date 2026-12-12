# -*- coding: utf-8 -*-
"""Built-in DuckDuckGo web lookup (stdlib only)."""

from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request

# DuckDuckGo Lite returns real results for this short agent and an empty
# page for a full browser string. Page fetches use the browser string.
_SEARCH_AGENT = "Mozilla/5.0"
_PAGE_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
_FETCH_TIMEOUT = 12
_PAGE_TIMEOUT = 8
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

_RESULT_LINK_RE = re.compile(
    r"<a\s[^>]*href=['\"]([^'\"]+)['\"][^>]*class=['\"]result-link['\"][^>]*>(.*?)</a>",
    re.IGNORECASE | re.DOTALL,
)
_RESULT_SNIPPET_RE = re.compile(
    r"class=['\"]result-snippet['\"][^>]*>(.*?)</td>",
    re.IGNORECASE | re.DOTALL,
)
_SCRIPT_RE = re.compile(r"(?is)<(script|style|noscript|svg)\b[^>]*>.*?</\1>")
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_ENTITY_RE = re.compile(r"&#x([0-9a-fA-F]+);|&#(\d+);|&amp;|&lt;|&gt;|&quot;|&#39;")


def needs_web_search(prompt: str) -> bool:
    text = (prompt or "").strip()
    if len(text) < 8:
        return False
    low = text.lower()
    if any(phrase in low for phrase in (
        "search the web", "search online", "look up", "look online",
        "browse the web", "on the internet", "from the web",
    )):
        return True
    if _RECENCY.search(text):
        return True
    if "?" in text and any(w in low for w in ("when", "where", "who ", "how much", "price", "news")):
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


def _clean_html_text(raw: str) -> str:
    text = _SCRIPT_RE.sub(" ", raw or "")
    text = _TAG_RE.sub(" ", text)

    def _ent(match: re.Match) -> str:
        hex_code, dec_code = match.group(1), match.group(2)
        if hex_code:
            return chr(int(hex_code, 16))
        if dec_code:
            return chr(int(dec_code))
        return {
            "&amp;": "&", "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#39;": "'",
        }.get(match.group(0), " ")

    text = _ENTITY_RE.sub(_ent, text)
    return _WS_RE.sub(" ", text).strip()


def parse_lite_results(html: str, max_results: int = 5) -> list[dict[str, str]]:
    """Pull titles, URLs, and excerpts straight from DuckDuckGo Lite HTML."""
    links = _RESULT_LINK_RE.findall(html or "")
    snippets = [_clean_html_text(chunk) for chunk in _RESULT_SNIPPET_RE.findall(html or "")]
    seen: set[str] = set()
    results: list[dict[str, str]] = []
    for index, (href, title_html) in enumerate(links):
        url = _decode_ddg_href(href.strip())
        if not url.startswith("http") or "duckduckgo.com" in url:
            continue
        key = url.split("?")[0]
        if key in seen:
            continue
        seen.add(key)
        title = _clean_html_text(title_html) or url
        snippet = snippets[index] if index < len(snippets) else ""
        results.append({"title": title, "url": url, "snippet": snippet})
        if len(results) >= max_results:
            break
    return results


def duckduckgo_search(query: str, max_results: int = 5) -> list[dict[str, str]]:
    payload = urllib.parse.urlencode({"q": query}).encode("utf-8")
    req = urllib.request.Request(
        _LITE_URL,
        data=payload,
        headers={
            "User-Agent": _SEARCH_AGENT,
            "Accept": "text/html",
            "Content-Type": "application/x-www-form-urlencoded",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=_FETCH_TIMEOUT) as resp:
        html = resp.read().decode("utf-8", "replace")

    results = parse_lite_results(html, max_results=max_results)
    # Open a page only when DuckDuckGo's own excerpt is too thin.
    for item in results:
        if len(item.get("snippet") or "") >= 40:
            continue
        page = fetch_page_text(item["url"], limit=900)
        if len(page) >= 80:
            item["snippet"] = page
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
            urllib.request.Request(url, headers={"User-Agent": _SEARCH_AGENT}),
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
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": _PAGE_AGENT,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "en",
            },
        )
        with urllib.request.urlopen(req, timeout=_PAGE_TIMEOUT) as resp:
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if ctype and "html" not in ctype and "text" not in ctype:
                return ""
            raw = resp.read(180_000).decode("utf-8", "replace")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return ""
    text = _clean_html_text(raw)
    if text.count("{") > 8 and "function" in text[:400]:
        return ""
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