"""Copilot, knowledge documents and reports schemas."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.common import PyObjectId


class DocumentOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    title: str
    filename: str
    content_type: str
    size: int
    status: Literal["queued", "indexing", "ready", "failed"]
    pages: int | None = None
    chunks: int | None = None
    error: str | None = None
    demo: bool = False
    uploaded_by_name: str | None = None
    created_at: datetime
    indexed_at: datetime | None = None


class ChatIn(BaseModel):
    message: str = Field(min_length=2, max_length=1000)
    session_id: str | None = None
    tz: str = Field("UTC", max_length=64)

    @field_validator("message")
    @classmethod
    def _strip(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Type a question")
        return v


class SourceOut(BaseModel):
    n: int
    kind: Literal["document", "incident", "query"]
    title: str
    url: str
    snippet: str
    page: int | None = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime
    sources: list[SourceOut] = Field(default_factory=list)
    cited: list[int] = Field(default_factory=list)
    mode: str | None = None
    tool_calls: list[dict] = Field(default_factory=list)
    model: str | None = None


class SessionSummary(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    title: str
    updated_at: datetime
    message_count: int = 0


class SessionOut(SessionSummary):
    messages: list[ChatMessage]


class ChatOut(BaseModel):
    session_id: str
    message: ChatMessage


class CopilotStatus(BaseModel):
    llm: bool
    model: str | None
    documents: int
    indexed_chunks: int | None


class ReportIn(BaseModel):
    kind: Literal["daily", "weekly"]
    day: date = Field(description="Any day in the period (local date)")
    tz: str = Field("UTC", max_length=64)


class ReportOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    kind: Literal["daily", "weekly"]
    title: str
    period_label: str
    since: datetime
    until: datetime
    tz: str
    status: Literal["queued", "running", "ready", "failed"]
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
    requested_by_name: str | None = None
    has_pdf: bool = False
    mismatches: int | None = None
    narrative_source: str | None = None
    validation: dict | None = None
    narrative: dict | None = None


# ---- Shift handover (Phase 9) ----------------------------------------------------------------


class HandoverIn(BaseModel):
    shift: Literal["previous", "current"] = Field(
        "previous", description="previous = the last finished shift; current = the shift so far"
    )


class HandoverReceiveIn(BaseModel):
    note: str | None = Field(None, max_length=500, description="Optional note from the incoming lead")


class HandoverOut(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    id: PyObjectId = Field(validation_alias="_id")
    source: Literal["schedule", "manual"]
    shift_label: str
    shift_start: datetime
    shift_end: datetime
    until: datetime
    tz: str
    status: Literal["queued", "running", "ready", "failed"]
    error: str | None = None
    created_at: datetime
    finished_at: datetime | None = None
    requested_by_name: str | None = None
    facts: dict | None = None
    narrative: dict | None = None
    validation: dict | None = None
    received_by_name: str | None = None
    received_at: datetime | None = None
    received_note: str | None = None
