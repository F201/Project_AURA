import json
import logging
import asyncio
from uuid import UUID
from fastapi import APIRouter, HTTPException, Depends, Security
from fastapi.responses import StreamingResponse
from fastapi.security.api_key import APIKeyHeader
from pydantic import BaseModel

from app.core.config import settings
from app.models.chat import ChatRequest, ChatResponse, PersistRequest

from core.brain.graph import brain
from core.services.engine import memory_engine
from core.services.memory import memory_service

router = APIRouter()
logger = logging.getLogger(__name__)

api_key_header = APIKeyHeader(name="Authorization", auto_error=False)


class CreateConversationRequest(BaseModel):
    title: str = "New Chat"


class UpdateConversationRequest(BaseModel):
    title: str | None = None


async def verify_internal_api_key(api_key_header: str = Security(api_key_header)):
    if not settings.INTERNAL_API_KEY:
        logger.error("INTERNAL_API_KEY is not configured in settings")
        raise HTTPException(status_code=500, detail="Internal API key not configured")

    token = api_key_header.replace("Bearer ", "") if api_key_header else None
    if token != settings.INTERNAL_API_KEY:
        raise HTTPException(status_code=403, detail="Could not validate credentials")
    return token


@router.options("")
async def chat_options():
    from fastapi import Response
    return Response(status_code=200)


@router.get("")
async def chat_get():
    return {"message": "AURA Chat endpoint active"}


# ── Conversation CRUD (powers Web Dashboard without requiring Supabase) ────────
@router.get("/conversations")
async def list_conversations(limit: int = 50):
    convos = await memory_service.list_conversations(exclude_voice=True, limit=limit)
    return {"conversations": convos}


@router.post("/conversations")
async def create_conversation(req: CreateConversationRequest):
    cid = await memory_service.create_conversation(title=req.title)
    if not cid:
        raise HTTPException(status_code=500, detail="Failed to create conversation")
    convo = await memory_service.get_conversation(cid)
    return convo.model_dump(mode="json") if convo else {"id": str(cid), "title": req.title}


@router.patch("/conversations/{conversation_id}")
async def update_conversation(conversation_id: str, req: UpdateConversationRequest):
    updated = await memory_service.update_conversation(conversation_id, title=req.title)
    if not updated:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return updated


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str):
    deleted = await memory_service.delete_conversation(conversation_id)
    return {"status": "deleted" if deleted else "not_found", "id": conversation_id}


@router.get("/conversations/{conversation_id}/messages")
async def get_conversation_messages(conversation_id: str, limit: int = 100):
    history = await memory_service.get_history(conversation_id, n=limit)
    return {"messages": history}


# ── Main Chat Endpoint ─────────────────────────────────────────────────────────
@router.post("")
async def chat(request: ChatRequest):
    try:
        conversation_id = request.conversation_id

        if not conversation_id:
            new_id = await memory_service.create_conversation(title="New Chat")
            conversation_id = str(new_id) if new_id else "default"

        initial_state = {
            "messages": [{"role": "user", "content": request.message}],
            "emotion": "neutral",
            "conversation_id": conversation_id,
            "identity": request.identity or "anonymous",
            "stream": request.stream,
            "mode": "text",
        }

        if request.stream:
            async def event_generator():
                try:
                    async for ev in brain.astream(initial_state):
                        yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                except Exception as stream_err:
                    logger.error(f"Stream error: {stream_err}", exc_info=True)
                    yield f"data: {json.dumps({'type': 'token', 'text': f'Maaf, terjadi gangguan: {stream_err}'}, ensure_ascii=False)}\n\n"
                yield "data: [DONE]\n\n"

            return StreamingResponse(
                event_generator(),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )

        config = {"configurable": {"thread_id": conversation_id}}
        result = await brain.ainvoke(initial_state, config=config)

        last_msg = result["messages"][-1].content
        emotion = result.get("emotion", "neutral")
        sources = result.get("sources") or None
        tools_used = result.get("tools_used") or None

        return ChatResponse(
            text=last_msg,
            emotion=emotion,
            conversation_id=conversation_id,
            tools_used=tools_used,
            sources=sources,
        )

    except Exception as e:
        logger.error(f"Chat error: {e}", exc_info=True)
        if request.stream:
            return StreamingResponse(
                iter([f"data: {json.dumps({'text': f'Brain Freeze: {str(e)}', 'emotion': 'confused'})}\n\n"]),
                media_type="text/event-stream",
            )

        return ChatResponse(
            text=f"Brain Freeze: {str(e)}",
            emotion="confused",
            conversation_id=request.conversation_id or "default",
        )


@router.post("/persist")
async def persist_chat(request: PersistRequest):
    conv_id = UUID(request.conversation_id)
    if request.messages:
        await memory_service.batch_add_messages(
            conv_id,
            [
                {"role": m.role, "content": m.content, "emotion": m.emotion}
                for m in request.messages
            ],
        )

    asyncio.create_task(
        memory_engine.extract_and_save_facts(conv_id, identity=request.identity or "anonymous")
    )

    return {
        "status": "success",
        "messages_persisted": len(request.messages) if request.messages else 0,
        "extraction_triggered": True,
    }


@router.post("/voice", dependencies=[Depends(verify_internal_api_key)])
async def chat_voice(request: ChatRequest):
    try:
        conversation_id = request.conversation_id
        if not conversation_id:
            new_id = await memory_service.create_conversation(
                title=f"Voice Session: {request.identity or 'anonymous'}"
            )
            conversation_id = str(new_id) if new_id else "default"

        initial_state = {
            "messages": [{"role": "user", "content": request.message}],
            "emotion": "neutral",
            "conversation_id": conversation_id,
            "identity": request.identity or "anonymous",
            "stream": True,
            "mode": "voice",
        }

        async def voice_event_generator():
            try:
                async for ev in brain.astream(initial_state):
                    etype = ev.get("type")
                    if etype in ("status", "expression", "emotion", "token"):
                        yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
            except Exception as stream_err:
                logger.error(f"Voice stream error: {stream_err}", exc_info=True)
                yield f"data: {json.dumps({'type': 'token', 'text': 'Maaf, terjadi gangguan sebentar.'}, ensure_ascii=False)}\n\n"
            yield "data: [DONE]\n\n"

        return StreamingResponse(
            voice_event_generator(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    except Exception as e:
        logger.error(f"Voice Chat error: {e}", exc_info=True)
        return StreamingResponse(
            iter([f"data: {json.dumps({'text': f'[sad] Brain Freeze: {str(e)}', 'emotion': 'sad'})}\n\n"]),
            media_type="text/event-stream",
        )
