from fastapi import APIRouter
from pydantic import BaseModel

from core.services.research import (
    scrape_webpage,
    search_arxiv_papers,
    search_semantic_scholar,
    web_search,
)

router = APIRouter()


class WebSearchRequest(BaseModel):
    query: str
    limit: int = 5


class ScrapeRequest(BaseModel):
    url: str


@router.post("/web-search")
async def api_web_search(req: WebSearchRequest):
    return await web_search(query=req.query, limit=req.limit)


@router.post("/scrape")
async def api_scrape(req: ScrapeRequest):
    return await scrape_webpage(url=req.url)


@router.get("/arxiv")
async def api_arxiv(q: str, limit: int = 5, sort_by: str = "relevance"):
    return await search_arxiv_papers(query=q, max_results=limit, sort_by=sort_by)


@router.get("/semantic-scholar")
async def api_semantic_scholar(q: str, limit: int = 5, year: str | None = None):
    return await search_semantic_scholar(query=q, limit=limit, year=year)
