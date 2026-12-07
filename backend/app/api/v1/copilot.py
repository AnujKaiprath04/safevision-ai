"""Safety Copilot: knowledge documents, chat with cited answers, chat history."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile, status
from fastapi.responses import FileResponse, Response

from app.api.deps import CurrentUser, Db, StreamUser, require_roles
from app.core.config import get_settings
from app.core.errors import AppError, FieldValidationError, NotFoundError, ServiceUnavailableError
from app.core.rate_limit import client_ip, hit
from app.models.common import parse_object_id
from app.models.copilot import ChatIn, ChatMessage, ChatOut, CopilotStatus, DocumentOut, SessionOut, SessionSummary
from app.models.user import Role
from app.rag import copilot
from app.rag.llm import LLMError, get_llm
from app.rag.text import TEXT_TYPES
from app.services import audit_service, jobs
from app.services.storage import delete as delete_file
from app.services.storage import path_for, save_upload

router = APIRouter(tags=["copilot"])
Manager = Annotated[dict[str, Any], Depends(require_roles(Role.ADMIN, Role.MANAGER))]
MEDIA = {".pdf": "application/pdf", ".md": "text/markdown", ".txt": "text/plain"}


# ---- knowledge documents --------------------------------------------------------------------


def _check_content(key: str, ext: str) -> None:
    """The extension is not enough: a PDF must start with %PDF-, text files must be UTF-8."""
    path = path_for(key)
    with path.open("rb") as fh:
        head = fh.read(64 * 1024)
    ok = head.startswith(b"%PDF-") if ext == ".pdf" else _is_utf8(head)
    if not ok:
        delete_file(key)
        raise AppError("The file content does not match its type", code="unsupported_file")


def _is_utf8(head: bytes) -> bool:
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as exc:
        # Only a multi-byte character cut at the end of a full 64 KB read is acceptable.
        return len(head) == 64 * 1024 and exc.start > len(head) - 4
    return b"\x00" not in head


@router.get("/documents", response_model=list[DocumentOut], summary="Knowledge documents (SOPs, guidelines)")
async def list_documents(user: CurrentUser, db: Db) -> list[DocumentOut]:
    return [DocumentOut.model_validate(d) async for d in db.documents.find().sort("created_at", -1)]


@router.post(
    "/documents",
    response_model=DocumentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a PDF, Markdown or text file",
)
async def upload_document(
    request: Request,
    user: Manager,
    db: Db,
    file: Annotated[UploadFile, File()],
    title: Annotated[str | None, Form(max_length=120)] = None,
) -> DocumentOut:
    key, size = await save_upload(file, "documents", TEXT_TYPES, get_settings().max_document_mb)
    ext = Path(key).suffix
    _check_content(key, ext)
    name = (file.filename or "document")[:200]
    doc = {
        "title": (title or "").strip() or Path(name).stem.replace("_", " ").replace("-", " ").strip()[:120] or "Document",
        "filename": name,
        "content_type": MEDIA[ext],
        "size": size,
        "file_key": key,
        "status": "queued",
        "demo": False,
        "uploaded_by": user["_id"],
        "uploaded_by_name": user.get("name"),
        "created_at": datetime.now(UTC),
    }
    doc["_id"] = (await db.documents.insert_one(doc)).inserted_id
    await audit_service.record(
        db, action="document.upload", entity_type="document", entity_id=str(doc["_id"]), actor=user, ip=client_ip(request)
    )
    await jobs.enqueue("index_document", str(doc["_id"]))
    return DocumentOut.model_validate(await db.documents.find_one({"_id": doc["_id"]}))


@router.post("/documents/{doc_id}/reindex", response_model=DocumentOut, summary="Index a document again")
async def reindex_document(doc_id: str, user: Manager, db: Db) -> DocumentOut:
    oid = parse_object_id(doc_id, "Document")
    if not await db.documents.find_one({"_id": oid}):
        raise NotFoundError("Document not found")
    await db.documents.update_one({"_id": oid}, {"$set": {"status": "queued", "error": None}})
    await jobs.enqueue("index_document", doc_id)
    return DocumentOut.model_validate(await db.documents.find_one({"_id": oid}))


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a document and its index entries")
async def delete_document(request: Request, doc_id: str, user: Manager, db: Db) -> Response:
    oid = parse_object_id(doc_id, "Document")
    doc = await db.documents.find_one_and_delete({"_id": oid})
    if not doc:
        raise NotFoundError("Document not found")
    from app.rag.indexing import remove_document

    try:
        remove_document(doc_id)
    finally:
        delete_file(doc["file_key"])
    await audit_service.record(
        db, action="document.delete", entity_type="document", entity_id=doc_id, actor=user, ip=client_ip(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/documents/{doc_id}/file", summary="Open the original file (token in query, for links)")
async def document_file(doc_id: str, user: StreamUser, db: Db) -> FileResponse:
    doc = await db.documents.find_one({"_id": parse_object_id(doc_id, "Document")})
    if not doc:
        raise NotFoundError("Document not found")
    path = path_for(doc["file_key"])
    if not path.is_file():
        raise NotFoundError("The file is missing")
    return FileResponse(
        path,
        media_type=doc["content_type"],
        filename=doc["filename"],
        content_disposition_type="inline",
        headers={"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"},
    )


# ---- chat -----------------------------------------------------------------------------------


@router.get("/copilot/status", response_model=CopilotStatus, summary="Is the LLM configured, and how much is indexed")
async def copilot_status(user: CurrentUser, db: Db) -> CopilotStatus:
    llm = get_llm()
    try:
        from app.rag.store import get_store

        chunks: int | None = get_store().count()
    except Exception:  # noqa: BLE001 - the vector store may be starting up
        chunks = None
    return CopilotStatus(
        llm=llm is not None,
        model=llm.model if llm else None,
        documents=await db.documents.count_documents({"status": "ready"}),
        indexed_chunks=chunks,
    )


def _message(role: str, content: str, **extra: Any) -> dict[str, Any]:
    return {"role": role, "content": content, "created_at": datetime.now(UTC), **extra}


@router.post("/copilot/chat", response_model=ChatOut, summary="Ask the Copilot (answers cite their sources)")
async def chat(body: ChatIn, user: CurrentUser, db: Db) -> ChatOut:
    try:
        ZoneInfo(body.tz)
    except (ZoneInfoNotFoundError, ValueError):
        raise FieldValidationError("tz", "Unknown time zone") from None
    await hit("copilot", str(user["_id"]), get_settings().copilot_requests_per_minute, 60)
    session = None
    if body.session_id:
        session = await db.copilot_sessions.find_one({"_id": parse_object_id(body.session_id, "Chat"), "user_id": user["_id"]})
        if not session:
            raise NotFoundError("Chat not found")
    history = [{"role": m["role"], "content": m["content"]} for m in (session or {}).get("messages", [])]
    try:
        ans = await copilot.answer(db, body.message, history, body.tz)
    except LLMError as exc:
        raise ServiceUnavailableError(str(exc), code="llm_unavailable") from exc
    reply = _message(
        "assistant",
        ans.text,
        sources=[s.__dict__ | {"data": None} for s in ans.sources],
        cited=ans.cited,
        mode=ans.mode,
        tool_calls=ans.tool_calls,
        model=ans.model,
    )
    for s in reply["sources"]:
        s.pop("data", None)
    now = datetime.now(UTC)
    question = _message("user", body.message)
    if session is None:
        res = await db.copilot_sessions.insert_one(
            {
                "user_id": user["_id"],
                "title": body.message[:80],
                "messages": [question, reply],
                "created_at": now,
                "updated_at": now,
            }
        )
        session_id = str(res.inserted_id)
    else:
        await db.copilot_sessions.update_one(
            {"_id": session["_id"]}, {"$push": {"messages": {"$each": [question, reply]}}, "$set": {"updated_at": now}}
        )
        session_id = str(session["_id"])
    return ChatOut(session_id=session_id, message=ChatMessage.model_validate(reply))


@router.get("/copilot/sessions", response_model=list[SessionSummary], summary="Your recent chats")
async def sessions(user: CurrentUser, db: Db) -> list[SessionSummary]:
    pipeline = [
        {"$match": {"user_id": user["_id"]}},
        {"$sort": {"updated_at": -1}},
        {"$limit": 50},
        {"$project": {"title": 1, "updated_at": 1, "message_count": {"$size": "$messages"}}},
    ]
    return [SessionSummary.model_validate(s) async for s in await db.copilot_sessions.aggregate(pipeline)]


@router.get("/copilot/sessions/{session_id}", response_model=SessionOut, summary="One chat with all messages")
async def get_session(session_id: str, user: CurrentUser, db: Db) -> SessionOut:
    s = await db.copilot_sessions.find_one({"_id": parse_object_id(session_id, "Chat"), "user_id": user["_id"]})
    if not s:
        raise NotFoundError("Chat not found")
    return SessionOut.model_validate({**s, "message_count": len(s["messages"])})


@router.delete("/copilot/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete a chat")
async def delete_session(session_id: str, user: CurrentUser, db: Db) -> Response:
    res = await db.copilot_sessions.delete_one({"_id": parse_object_id(session_id, "Chat"), "user_id": user["_id"]})
    if not res.deleted_count:
        raise NotFoundError("Chat not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
