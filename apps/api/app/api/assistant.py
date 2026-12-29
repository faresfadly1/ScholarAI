"""Conversations with the student-facing assistant (3.0).

``/api/assistant/ask`` and ``/api/assistant/history`` in ``genai`` stay as they are for the AI Lab and
the recorded evaluation.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import Field
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.assistant import writer
from app.assistant.engine import compose
from app.auth.security import current_user
from app.core.config import settings
from app.core.limits import limit
from app.db.session import SessionLocal, get_db
from app.genai.llm import browser_model
from app.genai.profiles import eligibility_profile, target_level, with_document_facts
from app.models.assistant import AssistantConversation, AssistantMessage
from app.models.entities import Document, DocumentFact, Profile, utcnow
from app.schemas.contracts import StrictModel

router = APIRouter(prefix="/api/assistant", tags=["Assistant"])
logger = logging.getLogger("scholarai")
DEMO_EMAIL = "alex@scholarai.demo"  # shared synthetic account: visitors' questions are never stored
MAX_CONVERSATIONS = 100


class ChatInput(StrictModel):
    question: str = Field(min_length=2, max_length=600)
    conversation_id: str | None = Field(None, max_length=36)
    context: dict | None = None
    use_profile: bool = False
    # "device": the browser rewrites the answer and sends it to /drafts for checking.
    # "hosted": an external provider rewrites it; share_profile is a separate consent.
    writer: Literal["none", "device", "hosted"] = "none"
    share_profile: bool = False


class DraftInput(StrictModel):
    text: str = Field(min_length=1, max_length=4000)
    message_id: str | None = Field(None, max_length=36)
    answer: dict | None = None


def _own(db, user, conversation_id: str) -> AssistantConversation:
    row = db.get(AssistantConversation, conversation_id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Conversation not found")
    return row


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _public(answer: dict) -> dict:
    return {k: v for k, v in answer.items() if k != "context"}


@router.get("/options")
def options(user=Depends(current_user)):
    """What the settings panel may offer. Nothing here is needed to get an answer."""
    return {
        "hosted": writer.hosted_available(),
        "hosted_provider": settings.hosted_llm_provider_name or None,
        "device_model": browser_model("base") if browser_model("base")["url"] else None,
        "stored": user.email != DEMO_EMAIL,
    }


@router.post("/chat")
def chat(
    body: ChatInput, request: Request, user=Depends(current_user), db: Session = Depends(get_db)
):
    limit(request, "assistant", 20, user.id)
    context = body.context if isinstance(body.context, dict) else None
    if body.conversation_id:
        context = _own(db, user, body.conversation_id).context
    profile, level = None, None
    if body.use_profile:
        row = db.scalar(select(Profile).where(Profile.user_id == user.id))
        facts = db.execute(
            select(DocumentFact.key, DocumentFact.value)
            .join(Document, Document.id == DocumentFact.document_id)
            .where(
                DocumentFact.user_id == user.id,
                Document.status == "Processed",
                Document.document_type != "Scholarship guide",
            )
            .order_by(DocumentFact.verified.desc(), DocumentFact.confidence.desc())
        ).all()
        data = with_document_facts(row.data if row else {}, [tuple(f) for f in facts])
        profile, level = eligibility_profile(data), target_level(data)
    user_id, store = user.id, user.email != DEMO_EMAIL
    question = re.sub(r"\s+", " ", body.question).strip()

    def events():
        # The request session is closed once the response starts, so the stream has its own.
        with SessionLocal() as own:
            yield _event("status", {"stage": "searching"})
            try:
                answer = compose(
                    own, question, profile=profile, target_level=level, context=context
                )
            except Exception as exc:
                logger.error(json.dumps({"event": "assistant_error", "error": type(exc).__name__}))
                yield _event("error", {"detail": "The answer could not be prepared. Please retry."})
                return
            answer["mode"] = "evidence"
            rewrite = answer["kind"] in writer.REWRITABLE and bool(answer["sources"])
            private = answer["used_profile"] and not body.share_profile
            yield _event("answer", _public(answer))
            if body.writer == "hosted" and rewrite and not private and writer.hosted_available():
                yield from _hosted(question, answer)
            saved = _store(own, user_id, body.conversation_id, question, answer) if store else {}
            done = {**saved, "context": answer["context"]}
            if body.writer == "device" and rewrite:
                done["rewrite"] = writer.messages(question, answer)
            yield _event("done", done)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-store"},
    )


def _hosted(question: str, answer: dict):
    if not writer.take_hosted_turn():
        yield _event("rewrite_skipped", {"reason": "daily_limit"})
        return
    yield _event("status", {"stage": "writing"})
    text = ""
    try:
        for piece in writer.stream_hosted(writer.messages(question, answer)):
            text += piece
            yield _event("delta", {"text": piece})
    except Exception as exc:  # the evidence answer is already on screen
        logger.error(json.dumps({"event": "assistant_writer_error", "error": type(exc).__name__}))
        yield _event("rewrite_skipped", {"reason": "unavailable"})
        return
    text = writer.finish(text, answer)
    if found := writer.problems(text, answer):
        logger.info(json.dumps({"event": "assistant_rewrite_rejected", "problems": found}))
        yield _event("rewrite_skipped", {"reason": "failed_check"})
        return
    answer.update(evidence_text=answer["text"], text=text.strip(), mode="hosted")
    yield _event("answer", _public(answer))


def _store(db, user_id: str, conversation_id: str | None, question: str, answer: dict) -> dict:
    row = db.get(AssistantConversation, conversation_id) if conversation_id else None
    if not row or row.user_id != user_id:
        row = AssistantConversation(user_id=user_id, title=question[:110])
        db.add(row)
        db.flush()
        old = db.scalars(
            select(AssistantConversation.id)
            .where(AssistantConversation.user_id == user_id)
            .order_by(AssistantConversation.updated_at.desc())
            .offset(MAX_CONVERSATIONS)
        ).all()
        if old:
            db.execute(delete(AssistantConversation).where(AssistantConversation.id.in_(old)))
    row.context = answer["context"]
    row.updated_at = utcnow()
    message = AssistantMessage(
        user_id=user_id, conversation_id=row.id, question=question, answer=_public(answer)
    )
    db.add(message)
    db.commit()
    return {"conversation_id": row.id, "message_id": message.id, "title": row.title}


@router.post("/drafts")
def check_draft(
    body: DraftInput, request: Request, user=Depends(current_user), db: Session = Depends(get_db)
):
    """Checks text written by the model in the student's own browser. A stored message is compared
    with the stored evidence, never with evidence sent by the browser."""
    limit(request, "assistant-drafts", 30, user.id)
    message = None
    if body.message_id:
        message = db.get(AssistantMessage, body.message_id)
        if not message or message.user_id != user.id:
            raise HTTPException(404, "Message not found")
        answer = dict(message.answer)
        answer["text"] = answer.get("evidence_text", answer["text"])
    else:
        answer = body.answer or {}
        if answer.get("lang") not in writer.LANGUAGE or not isinstance(answer.get("text"), str):
            raise HTTPException(422, "Nothing to check the draft against")
        answer["sources"] = [
            s
            for s in answer.get("sources") or []
            if isinstance(s, dict)
            and isinstance(s.get("n"), int)
            and isinstance(s.get("quote"), str)
        ]
    text = writer.finish(body.text, answer)
    if writer.problems(text, answer):
        return {"accepted": False}
    answer.update(evidence_text=answer["text"], text=text, mode="device")
    if message:
        message.answer = answer
        db.commit()
    return {"accepted": True, "answer": answer}


@router.get("/conversations")
def conversations(user=Depends(current_user), db: Session = Depends(get_db)):
    rows = db.execute(
        select(AssistantConversation, func.count(AssistantMessage.id))
        .outerjoin(AssistantMessage, AssistantMessage.conversation_id == AssistantConversation.id)
        .where(AssistantConversation.user_id == user.id)
        .group_by(AssistantConversation.id)
        .order_by(AssistantConversation.updated_at.desc())
        .limit(MAX_CONVERSATIONS)
    ).all()
    return {
        "items": [
            {"id": c.id, "title": c.title, "messages": n, "updated_at": c.updated_at.isoformat()}
            for c, n in rows
        ]
    }


@router.get("/conversations/{conversation_id}")
def conversation(conversation_id: str, user=Depends(current_user), db: Session = Depends(get_db)):
    row = _own(db, user, conversation_id)
    messages = db.scalars(
        select(AssistantMessage)
        .where(AssistantMessage.conversation_id == row.id)
        .order_by(AssistantMessage.created_at)
    )
    return {
        "id": row.id,
        "title": row.title,
        "messages": [
            {
                "id": m.id,
                "question": m.question,
                "answer": m.answer,
                "created_at": m.created_at.isoformat(),
            }
            for m in messages
        ],
    }


@router.delete("/conversations/{conversation_id}")
def delete_conversation(
    conversation_id: str, user=Depends(current_user), db: Session = Depends(get_db)
):
    db.delete(_own(db, user, conversation_id))
    db.commit()
    return {"ok": True}


@router.delete("/conversations")
def delete_conversations(user=Depends(current_user), db: Session = Depends(get_db)):
    db.execute(delete(AssistantConversation).where(AssistantConversation.user_id == user.id))
    db.commit()
    return {"ok": True}
