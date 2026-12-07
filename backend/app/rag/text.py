"""Turning documents and incidents into retrievable text chunks."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CHUNK_CHARS = 900
OVERLAP_CHARS = 150
TEXT_TYPES = {".pdf", ".md", ".txt"}


@dataclass
class Chunk:
    id: str
    text: str
    meta: dict[str, Any] = field(default_factory=dict)


def extract_pages(path: Path) -> list[str]:
    """One string per page (PDF) or one for the whole file (Markdown, text)."""
    if path.suffix.lower() == ".pdf":
        from pypdf import PdfReader

        return [(p.extract_text() or "") for p in PdfReader(str(path)).pages]
    return [path.read_text(encoding="utf-8", errors="replace")]


def _clean(s: str) -> str:
    s = s.replace("­", "").replace("\r", "")
    s = re.sub(r"[ \t]+", " ", s)
    return re.sub(r"\n{3,}", "\n\n", s).strip()


NUMBERED = re.compile(r"\n(?=\d+(?:\.\d+)*\.?\s+[A-Z])")  # "3. Head protection", "3.4 Responding to ..."
SECTION = re.compile(r"^(?:#{1,6}\s+(.+)|(\d+\.\s+[A-Z][^\n.]{2,70}))$")


def _heading(block: str) -> str | None:
    """A Markdown heading, or a numbered section title such as "3. Head protection" (PDF text)."""
    if not block.strip():
        return None
    m = SECTION.match(block.strip().splitlines()[0].strip())
    return (m.group(1) or m.group(2)).strip() if m else None


def chunk_pages(doc_id: str, title: str, pages: list[str]) -> list[Chunk]:
    """Paragraph-aware chunks of about CHUNK_CHARS with overlap. Each chunk keeps its page and section."""
    chunks: list[Chunk] = []
    section = None
    for page_no, raw in enumerate(pages, start=1):
        # PDF text has no blank lines between paragraphs; numbered clauses are the natural breaks.
        text = NUMBERED.sub("\n\n", _clean(raw))
        if not text:
            continue
        buf, buf_section = "", section
        for para in re.split(r"\n\s*\n", text):
            heading = _heading(para)
            if buf and len(buf) + len(para) + 2 > CHUNK_CHARS:
                chunks.append(_make(doc_id, title, page_no, buf_section, buf, len(chunks)))
                buf, buf_section = buf[-OVERLAP_CHARS:].split(" ", 1)[-1] + "\n\n" + para, heading or section
            else:
                buf = f"{buf}\n\n{para}" if buf else para
                if heading and buf == para:
                    buf_section = heading
            section = heading or section
            while len(buf) > CHUNK_CHARS * 1.5:  # one very long paragraph
                cut = buf.rfind(" ", 0, CHUNK_CHARS)
                cut = cut if cut > 0 else CHUNK_CHARS
                chunks.append(_make(doc_id, title, page_no, buf_section, buf[:cut], len(chunks)))
                buf, buf_section = buf[max(0, cut - OVERLAP_CHARS) :], section
        if buf.strip():
            chunks.append(_make(doc_id, title, page_no, buf_section, buf, len(chunks)))
    return chunks


def _make(doc_id: str, title: str, page: int, section: str | None, text: str, n: int) -> Chunk:
    return Chunk(
        id=f"doc:{doc_id}:{n}",
        text=text.strip(),
        meta={"kind": "document", "doc_id": doc_id, "title": title, "page": page, "section": section or ""},
    )


def _fmt(d: datetime | None) -> str:
    if not d:
        return "unknown time"
    d = d.replace(tzinfo=UTC) if d.tzinfo is None else d
    return d.astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def incident_chunk(doc: dict[str, Any]) -> Chunk:
    """A short factual paragraph per incident, so questions like "why was the dock flagged" can retrieve it."""
    notes = [h.get("note") for h in doc.get("history") or [] if h.get("note")]
    trace = [t for t in doc.get("rule_trace") or [] if not t.startswith("Demo data")]
    lines = [
        f"Incident: {doc.get('title')} ({doc.get('violation')}), severity {doc.get('severity')}, "
        f"risk {doc.get('risk_score')}/100, status {str(doc.get('status', '')).replace('_', ' ')}.",
        f"Camera {doc.get('camera_name') or 'unknown'}, zone {doc.get('zone_name') or 'none'}, "
        f"detected {_fmt(doc.get('detected_at'))}, model confidence {round((doc.get('confidence') or 0) * 100)}%.",
    ]
    if trace:
        lines.append("Why it fired: " + "; ".join(trace[:6]))
    if notes:
        lines.append("Officer notes: " + " | ".join(notes))
    if doc.get("demo"):
        lines.append("This is generated demo data.")
    detected = doc.get("detected_at")
    return Chunk(
        id=f"inc:{doc['_id']}",
        text="\n".join(lines),
        meta={
            "kind": "incident",
            "incident_id": str(doc["_id"]),
            "title": f"{doc.get('title')} · {doc.get('camera_name') or ''} · {_fmt(detected)}",
            "violation": doc.get("violation") or "",
            "zone": doc.get("zone_name") or "",
            "camera_id": str(doc.get("camera_id") or ""),
            "detected_ts": int(detected.timestamp()) if isinstance(detected, datetime) else 0,
            "demo": bool(doc.get("demo")),
        },
    )
