from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from pydantic import BaseModel
import io
import logging
import asyncio
from uuid import UUID

from app.models.chat import SessionRequest, SessionResponse, MemoryExtractionRequest
from app.api.v1.chat import verify_internal_api_key
from core.services.db import db
from core.services.engine import memory_engine
from core.services.memory import memory_service
from core.services.settings import settings_service

router = APIRouter()
logger = logging.getLogger(__name__)


class CreateFactRequest(BaseModel):
    identity: str = "anonymous"
    fact: str
    category: str = "general"
    importance: float = 0.7


@router.get("/list")
async def list_memories(identity: str | None = None, limit: int = 100):
    items = await memory_service.list_memories(identity=identity, limit=limit)
    return {"memories": items, "count": len(items)}


@router.post("/facts")
async def add_fact(req: CreateFactRequest):
    if not req.fact.strip():
        raise HTTPException(status_code=400, detail="Fact cannot be empty")
    saved = await memory_service.upsert_fact(
        identity=req.identity,
        fact=req.fact,
        category=req.category,
        importance=req.importance,
    )
    return {"status": "success", "memory": saved}


@router.delete("/{memory_id}")
async def delete_memory(memory_id: str):
    deleted = await memory_service.delete_memory(memory_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Memory not found")
    return {"status": "deleted", "id": memory_id}


@router.get("/stats")
async def get_stats():
    return await asyncio.to_thread(db.get_stats)


@router.get("/logs")
async def get_logs(limit: int = 100):
    logs = await asyncio.to_thread(db.list_logs, limit)
    return {"logs": logs}


@router.post("/upload")
async def upload_memory(file: UploadFile = File(...), _=Depends(verify_internal_api_key)):
    filename = file.filename
    content = await file.read()
    text = ""

    if filename.endswith(".pdf"):
        try:
            from pypdf import PdfReader
            pdf = PdfReader(io.BytesIO(content))
            for page in pdf.pages:
                text += (page.extract_text() or "") + "\n"
        except Exception as e:
            raise HTTPException(status_code=400, detail=f"Invalid PDF: {str(e)}")
    else:
        text = content.decode("utf-8")

    if not text.strip():
        return {"status": "skipped", "reason": "Empty text"}

    chunks = [text[i : i + 500] for i in range(0, len(text), 450) if text[i : i + 500].strip()]

    count = 0
    for chunk in chunks:
        await memory_service.store(
            text=chunk,
            metadata={"source": filename, "type": "document"},
        )
        count += 1

    return {"status": "success", "file": filename, "chunks_ingested": count}


@router.get("/search")
async def search_memory(query: str, limit: int = 5, identity: str | None = None):
    results = await memory_service.search_detailed(query, limit=limit, identity=identity)
    return {"query": query, "results": results}


@router.post("/session", response_model=SessionResponse)
async def get_voice_session(request: SessionRequest, _=Depends(verify_internal_api_key)):
    conv_id = await memory_service.get_or_create_conversation(
        request.identity,
        request.title or "Voice Session",
    )

    if not conv_id:
        raise HTTPException(status_code=500, detail="Failed to initialize session")

    ltm = await memory_service.get_long_term_memories(request.identity)

    asyncio.create_task(settings_service.get_settings())
    asyncio.create_task(settings_service.get_api_keys())

    return SessionResponse(
        conversation_id=str(conv_id),
        is_returning_user=bool(ltm),
        long_term_memory=ltm,
    )


@router.post("/extract")
async def extract_and_save(request: MemoryExtractionRequest, _=Depends(verify_internal_api_key)):
    saved = await memory_engine.extract_and_save_facts(
        request.conversation_id, identity=request.identity
    )
    return {"status": "success", "facts_saved": len(saved), "extracted": saved}


@router.get("/history/{conversation_id}")
async def get_history(conversation_id: str, n: int = 50, _=Depends(verify_internal_api_key)):
    try:
        history = await memory_service.get_history(UUID(conversation_id), n)
        return {"history": history}
    except Exception as e:
        logger.error(f"Error fetching history for {conversation_id}: {e}")
        return {"history": []}
