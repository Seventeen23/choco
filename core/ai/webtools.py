"""Keyless web tools for the LLM: search + page fetching via the Jina reader.

r.jina.ai proxies requests from its own infrastructure (keyless, rate-limited),
which keeps us independent of datacenter-IP blocks on search engines. Parsing is
defensive — failures degrade to friendly error strings the model can relay.
Both functions are sync and run in a worker thread via execute_tool_call.
"""
import ipaddress
import re
import socket
from html import unescape
from urllib.parse import parse_qs, quote, unquote, urlsplit

import httpx

_READER_BASE = "https://r.jina.ai/"
_TIMEOUT = 25.0
_SEARCH_RESULTS = 5
_FETCH_TEXT_CAP = 3500


def _is_public_http_url(url: str) -> bool:
    try:
        parts = urlsplit(url.strip())
        if parts.scheme not in ("http", "https") or not parts.hostname:
            return False
        host = parts.hostname
        if host == "localhost" or host.endswith(".local") or host.endswith(".internal"):
            return False
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80))
        for info in infos[:4]:
            addr = ipaddress.ip_address(info[4][0])
            if not addr.is_global:
                return False
        return True
    except (ValueError, OSError):
        return False


def _unwrap_ddg(href: str) -> str:
    """DDG wraps targets in /l/?uddg=<encoded-url>; unwrap when present."""
    if "uddg=" in href:
        qs = parse_qs(urlsplit(href).query)
        if "uddg" in qs:
            return unquote(qs["uddg"][0])
    return href


# ---------- search ----------

_RESULT_HEAD = re.compile(r"^##\s+\[(.+?)\]\((https?://[^)\s]+)\)", re.M)


def _clean_md(text: str) -> str:
    return re.sub(r"\*+", "", unescape(text)).strip()


def web_search(query: str) -> str:
    query = (query or "").strip()
    if not query:
        return "Error: a search query is required."
    target = f"https://html.duckduckgo.com/html/?q={quote(query)}"
    try:
        res = httpx.get(_READER_BASE + target, timeout=_TIMEOUT)
        res.raise_for_status()
        page = res.text
    except Exception:
        return "Search is unavailable right now."

    matches = list(_RESULT_HEAD.finditer(page))
    results = []
    for i, m in enumerate(matches):
        title = _clean_md(m.group(1))
        url = _unwrap_ddg(m.group(2))
        if "duckduckgo.com/y.js" in url:  # sponsored redirect
            continue
        # snippet: next informative bracketed/plain line before the next heading
        tail = page[m.end():matches[i + 1].start() if i + 1 < len(matches) else len(page)]
        snippet = ""
        for raw in tail.splitlines():
            line = raw.strip()
            if not line or line.startswith(("[![", "Ad")):
                continue
            inner = re.match(r"^\[(.{40,}?)]\(", line) or re.match(r"^(.{40,})$", line)
            if inner and "privacy protected by DuckDuckGo" not in line:
                snippet = _clean_md(inner.group(1))
                break
        results.append((title, url, snippet[:280]))
        if len(results) >= _SEARCH_RESULTS:
            break

    if not results:
        return "No search results found."
    lines = []
    for n, (title, url, snippet) in enumerate(results, 1):
        block = f"{n}. {title}\n   {url}"
        if snippet:
            block += f"\n   {snippet}"
        lines.append(block)
    return "\n".join(lines)


# ---------- fetch ----------

def fetch_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return "Error: a URL is required."
    if not _is_public_http_url(url):
        return "Error: only public http(s) URLs can be fetched."
    try:
        res = httpx.get(_READER_BASE + url, timeout=_TIMEOUT)
        res.raise_for_status()
        page = res.text
    except Exception:
        return "Couldn't fetch that page."

    # Drop the reader's own header block ("Title:", "URL Source:", "Markdown Content:")
    marker = "Markdown Content:"
    if page.startswith("Title:") and marker in page:
        page = page.split(marker, 1)[1]
    page = page.strip()
    if not page:
        return "That page has no readable content."
    if len(page) > _FETCH_TEXT_CAP:
        return page[:_FETCH_TEXT_CAP] + "…"
    return page
