"""
Research tools for Project AURA (ASE Lab):
- Firecrawl: web search & clean markdown webpage scraping
- arXiv: academic paper search (free, no API key required)
- Semantic Scholar: academic paper search with citation counts & TL;DR
"""
from __future__ import annotations

import logging
import os
import re
import xml.etree.ElementTree as ET
from typing import Any, Optional
from urllib.parse import quote_plus

import httpx

from core.services.settings import settings_service

logger = logging.getLogger(__name__)

CLOUD_FIRECRAWL_URL = "https://api.firecrawl.dev/v2"
ARXIV_API_URL = "https://export.arxiv.org/api/query"
SEMANTIC_SCHOLAR_URL = "https://api.semanticscholar.org/graph/v1/paper/search"


def _normalize_firecrawl_url(raw_url: Optional[str]) -> str:
    url = (raw_url or CLOUD_FIRECRAWL_URL).strip().rstrip("/")
    if not url.endswith("/v1") and not url.endswith("/v2"):
        url = f"{url}/v2"
    return url


def _is_local_firecrawl(base_url: str) -> bool:
    lower = base_url.lower()
    return "api.firecrawl.dev" not in lower


async def _get_firecrawl_config() -> tuple[str, Optional[str], bool]:
    """Return (base_url, api_key, is_local)."""
    raw_url = await _get_api_key("firecrawl_base_url", "FIRECRAWL_BASE_URL")
    api_key = await _get_api_key("firecrawl_api_key", "FIRECRAWL_API_KEY")
    base_url = _normalize_firecrawl_url(raw_url)
    return base_url, api_key, _is_local_firecrawl(base_url)

# OpenAI-compatible tool schemas for OpenRouter / OpenAI / Groq / Ollama
RESEARCH_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "web_search",
            "description": (
                "Search the web using Firecrawl for up-to-date information, documentation, "
                "engineering blogs, libraries, or general research topics."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Search query string."},
                    "limit": {
                        "type": "integer",
                        "description": "Number of results to return (1-8).",
                        "default": 5,
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "scrape_webpage",
            "description": (
                "Scrape and extract clean markdown text from a specific webpage URL using Firecrawl "
                "(useful for reading documentation, articles, or web pages in detail)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "url": {"type": "string", "description": "Full HTTP/HTTPS URL to scrape."},
                },
                "required": ["url"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_arxiv_papers",
            "description": (
                "Search academic preprints and research papers on arXiv (CS, Software Engineering, AI, etc.). "
                "Returns titles, authors, publication dates, abstracts, and PDF links."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Topic, keywords, or paper title to search on arXiv.",
                    },
                    "max_results": {
                        "type": "integer",
                        "description": "Maximum number of papers to return (1-10).",
                        "default": 5,
                    },
                    "sort_by": {
                        "type": "string",
                        "enum": ["relevance", "lastUpdatedDate", "submittedDate"],
                        "default": "relevance",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_semantic_scholar",
            "description": (
                "Search peer-reviewed academic papers on Semantic Scholar with citation counts, "
                "venues, years, abstracts, and open-access PDF links."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Research query, method name, or paper title.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Maximum number of papers to return (1-10).",
                        "default": 5,
                    },
                    "year": {
                        "type": "string",
                        "description": "Optional year or range filter, e.g. '2024' or '2022-2026'.",
                    },
                },
                "required": ["query"],
            },
        },
    },
]


def _strip_html(html: str, max_chars: int = 5000) -> str:
    text = re.sub(r"<(script|style|noscript)[^>]*>[\s\S]*?</\1>", " ", html, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


async def _get_api_key(field_name: str, env_name: str) -> Optional[str]:
    try:
        keys = await settings_service.get_api_keys()
        val = keys.get(field_name)
        if val and str(val).strip():
            return str(val).strip()
    except Exception:
        pass
    env_val = os.getenv(env_name)
    return env_val.strip() if env_val and env_val.strip() else None


async def web_search(query: str, limit: int = 5) -> dict[str, Any]:
    limit = max(1, min(int(limit or 5), 8))
    base_url, api_key, is_local = await _get_firecrawl_config()

    if not api_key and not is_local:
        return {
            "tool": "web_search",
            "ok": False,
            "summary": (
                "Firecrawl belum dikonfigurasi. Isi FIRECRAWL_API_KEY (untuk Firecrawl Cloud) "
                "atau set FIRECRAWL_BASE_URL=http://localhost:3002/v1 (untuk Local/Self-Hosted Firecrawl tanpa API key) "
                "di file .env atau menu API Keys dashboard."
            ),
            "sources": [],
        }

    headers = {"Content-Type": "application/json"}
    if api_key and not is_local:
        headers["Authorization"] = f"Bearer {api_key}"

    def _format_search_results(payload: dict[str, Any]) -> dict[str, Any]:
        raw_data = payload.get("data")
        if isinstance(raw_data, dict):
            items = (raw_data.get("web") or []) + (raw_data.get("news") or [])
        elif isinstance(raw_data, list):
            items = raw_data
        else:
            items = []
        sources = []
        lines = []
        for idx, item in enumerate(items[:limit], start=1):
            title = item.get("title") or item.get("metadata", {}).get("title") or "Web Result"
            url = item.get("url") or item.get("metadata", {}).get("sourceURL") or ""
            snippet = (
                item.get("description")
                or (item.get("markdown") or "")[:360].replace("\n", " ")
            ).strip()
            sources.append(
                {
                    "type": "firecrawl",
                    "title": title,
                    "url": url,
                    "snippet": snippet,
                }
            )
            lines.append(f"{idx}. **{title}**\n   URL: {url}\n   Ringkasan: {snippet}")
        return {
            "tool": "web_search",
            "ok": True,
            "summary": "\n".join(lines) if lines else f"Tidak ada hasil web untuk: {query}",
            "sources": sources,
        }

    req_body = {
        "query": query,
        "limit": limit,
        "scrapeOptions": {"formats": ["markdown"]},
    }

    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(
                f"{base_url}/search",
                headers=headers,
                json=req_body,
            )
            resp.raise_for_status()
            payload = resp.json()
        return _format_search_results(payload)
    except Exception as e:
        logger.warning(f"Firecrawl web_search failed on {base_url}: {e}")
        # Optional Cloud Firecrawl fallback if local Firecrawl fails and a cloud key is configured
        if is_local and api_key:
            try:
                cloud_headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {api_key}",
                }
                async with httpx.AsyncClient(timeout=25.0) as client:
                    resp = await client.post(
                        f"{CLOUD_FIRECRAWL_URL}/search",
                        headers=cloud_headers,
                        json=req_body,
                    )
                    resp.raise_for_status()
                    payload = resp.json()
                return _format_search_results(payload)
            except Exception as cloud_err:
                logger.error(f"Cloud Firecrawl fallback search failed: {cloud_err}")
                e = cloud_err
        return {
            "tool": "web_search",
            "ok": False,
            "summary": f"Firecrawl search error: {e}",
            "sources": [],
        }


async def scrape_webpage(url: str) -> dict[str, Any]:
    base_url, api_key, is_local = await _get_firecrawl_config()

    if api_key or is_local:
        attempts: list[tuple[str, dict[str, str]]] = []
        primary_headers = {"Content-Type": "application/json"}
        if api_key and not is_local:
            primary_headers["Authorization"] = f"Bearer {api_key}"
        attempts.append((base_url, primary_headers))
        if is_local and api_key:
            attempts.append(
                (
                    CLOUD_FIRECRAWL_URL,
                    {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
                )
            )

        for target_url, headers in attempts:
            try:
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        f"{target_url}/scrape",
                        headers=headers,
                        json={"url": url, "formats": ["markdown"], "onlyMainContent": True},
                    )
                    resp.raise_for_status()
                    data = resp.json().get("data") or {}

                markdown = (data.get("markdown") or "").strip()[:5000]
                title = (data.get("metadata") or {}).get("title") or url
                return {
                    "tool": "scrape_webpage",
                    "ok": True,
                    "summary": f"Title: {title}\nURL: {url}\n\n{markdown}",
                    "sources": [
                        {
                            "type": "firecrawl",
                            "title": title,
                            "url": url,
                            "snippet": markdown[:260].replace("\n", " "),
                        }
                    ],
                }
            except Exception as e:
                logger.warning(f"Firecrawl scrape failed on {target_url} ({e}); trying next fallback.")

    # Lightweight direct HTTP fallback when Firecrawl key isn't set
    try:
        async with httpx.AsyncClient(timeout=20.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "AURA-ASE-ResearchBot/1.0"})
            resp.raise_for_status()
            text = _strip_html(resp.text, max_chars=4500)
        return {
            "tool": "scrape_webpage",
            "ok": True,
            "summary": f"URL: {url}\n\n{text}",
            "sources": [{"type": "web", "title": url, "url": url, "snippet": text[:240]}],
        }
    except Exception as e:
        logger.error(f"Direct webpage fetch failed for {url}: {e}")
        return {
            "tool": "scrape_webpage",
            "ok": False,
            "summary": f"Gagal mengambil halaman {url}: {e}",
            "sources": [],
        }


async def search_arxiv_papers(
    query: str,
    max_results: int = 5,
    sort_by: str = "relevance",
) -> dict[str, Any]:
    max_results = max(1, min(int(max_results or 5), 10))
    valid_sorts = {"relevance", "lastUpdatedDate", "submittedDate"}
    sort_param = sort_by if sort_by in valid_sorts else "relevance"

    url = (
        f"{ARXIV_API_URL}?search_query=all:{quote_plus(query)}"
        f"&start=0&max_results={max_results}&sortBy={sort_param}&sortOrder=descending"
    )
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(url, headers={"User-Agent": "AURA-ASE-ResearchBot/1.0"})
            resp.raise_for_status()

        root = ET.fromstring(resp.text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        entries = root.findall("atom:entry", ns)

        sources = []
        lines = []
        for idx, entry in enumerate(entries, start=1):
            title = " ".join((entry.findtext("atom:title", "", ns) or "").split())
            summary = " ".join((entry.findtext("atom:summary", "", ns) or "").split())
            published = (entry.findtext("atom:published", "", ns) or "")[:10]
            year = published[:4] if len(published) >= 4 else ""
            entry_id = (entry.findtext("atom:id", "", ns) or "").strip()
            authors = [
                a.findtext("atom:name", "", ns).strip()
                for a in entry.findall("atom:author", ns)
                if a.findtext("atom:name", "", ns)
            ]
            pdf_url = entry_id.replace("/abs/", "/pdf/") if "/abs/" in entry_id else entry_id

            sources.append(
                {
                    "type": "arxiv",
                    "title": title,
                    "url": entry_id,
                    "pdf_url": pdf_url,
                    "authors": authors[:4],
                    "year": year,
                    "snippet": summary[:320],
                }
            )
            author_str = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
            lines.append(
                f"{idx}. **{title}** ({year})\n"
                f"   Penulis: {author_str}\n"
                f"   Link: {entry_id} | PDF: {pdf_url}\n"
                f"   Abstrak: {summary[:420]}"
            )

        return {
            "tool": "search_arxiv_papers",
            "ok": True,
            "summary": "\n".join(lines) if lines else f"Tidak ditemukan paper arXiv untuk: {query}",
            "sources": sources,
        }
    except Exception as e:
        logger.error(f"arXiv search failed: {e}")
        return {
            "tool": "search_arxiv_papers",
            "ok": False,
            "summary": f"arXiv search error: {e}",
            "sources": [],
        }


async def search_semantic_scholar(
    query: str,
    limit: int = 5,
    year: Optional[str] = None,
) -> dict[str, Any]:
    limit = max(1, min(int(limit or 5), 10))
    api_key = await _get_api_key("semantic_scholar_api_key", "SEMANTIC_SCHOLAR_API_KEY")

    params: dict[str, Any] = {
        "query": query,
        "limit": limit,
        "fields": "title,authors,year,venue,citationCount,abstract,url,openAccessPdf,tldr",
    }
    if year:
        params["year"] = year

    headers = {"User-Agent": "AURA-ASE-ResearchBot/1.0"}
    if api_key:
        headers["x-api-key"] = api_key

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(SEMANTIC_SCHOLAR_URL, params=params, headers=headers)
            resp.raise_for_status()
            data = resp.json().get("data") or []

        sources = []
        lines = []
        for idx, p in enumerate(data, start=1):
            title = p.get("title") or "Untitled Paper"
            paper_url = p.get("url") or ""
            pdf_url = (p.get("openAccessPdf") or {}).get("url") or ""
            authors = [a.get("name", "") for a in (p.get("authors") or []) if a.get("name")]
            p_year = str(p.get("year") or "")
            venue = p.get("venue") or ""
            citations = p.get("citationCount") or 0
            tldr = (p.get("tldr") or {}).get("text") or ""
            abstract = (p.get("abstract") or "").strip()
            snippet = tldr or abstract[:320]

            sources.append(
                {
                    "type": "semantic_scholar",
                    "title": title,
                    "url": paper_url,
                    "pdf_url": pdf_url,
                    "authors": authors[:4],
                    "year": p_year,
                    "venue": venue,
                    "citations": citations,
                    "snippet": snippet,
                }
            )
            author_str = ", ".join(authors[:3]) + (" et al." if len(authors) > 3 else "")
            lines.append(
                f"{idx}. **{title}** ({p_year}{', ' + venue if venue else ''}) — {citations} sitasi\n"
                f"   Penulis: {author_str}\n"
                f"   Link: {paper_url}" + (f" | PDF: {pdf_url}" if pdf_url else "") + "\n"
                f"   Ringkasan: {snippet[:420]}"
            )

        return {
            "tool": "search_semantic_scholar",
            "ok": True,
            "summary": "\n".join(lines) if lines else f"Tidak ditemukan paper Semantic Scholar untuk: {query}",
            "sources": sources,
        }
    except Exception as e:
        logger.error(f"Semantic Scholar search failed: {e}")
        return {
            "tool": "search_semantic_scholar",
            "ok": False,
            "summary": f"Semantic Scholar search error: {e}",
            "sources": [],
        }


async def execute_research_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "web_search":
        return await web_search(
            query=str(arguments.get("query", "")),
            limit=int(arguments.get("limit", 5)),
        )
    if name == "scrape_webpage":
        return await scrape_webpage(url=str(arguments.get("url", "")))
    if name == "search_arxiv_papers":
        return await search_arxiv_papers(
            query=str(arguments.get("query", "")),
            max_results=int(arguments.get("max_results", 5)),
            sort_by=str(arguments.get("sort_by", "relevance")),
        )
    if name == "search_semantic_scholar":
        return await search_semantic_scholar(
            query=str(arguments.get("query", "")),
            limit=int(arguments.get("limit", 5)),
            year=arguments.get("year"),
        )
    return {
        "tool": name,
        "ok": False,
        "summary": f"Unknown tool: {name}",
        "sources": [],
    }
