"""Offline stand-ins for the RAG pieces: hashing embeddings, overlap reranker, in-memory Chroma, scripted LLM."""

from __future__ import annotations

import contextlib
import copy
import json
from collections.abc import Callable
from typing import Any

import chromadb
from chromadb.config import Settings

from app.rag.llm import reset_llm, set_llm
from app.rag.models import HashingEmbedder, OverlapReranker, reset_models, set_models
from app.rag.store import COLLECTION, KnowledgeStore, set_store


def fresh_store() -> KnowledgeStore:
    client = chromadb.EphemeralClient(settings=Settings(anonymized_telemetry=False, allow_reset=True))
    with contextlib.suppress(Exception):  # the collection does not exist on first use
        client.delete_collection(COLLECTION)
    return KnowledgeStore(client)


def install() -> KnowledgeStore:
    store = fresh_store()
    set_store(store)
    set_models(HashingEmbedder(), OverlapReranker())
    set_llm(None)
    return store


def uninstall() -> None:
    set_store(None)
    reset_models()
    reset_llm()


Reply = dict[str, Any] | Callable[[list[dict[str, Any]]], dict[str, Any]] | Exception


class ScriptedLLM:
    """Returns the scripted replies in order and records every call."""

    model = "fake-llm"

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.calls: list[tuple[list[dict[str, Any]], list[dict] | None]] = []

    async def chat(self, messages: list[dict[str, Any]], tools: list[dict] | None = None) -> dict[str, Any]:
        self.calls.append((copy.deepcopy(messages), tools))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return r(messages) if callable(r) else r


def text(content: str) -> dict[str, Any]:
    return {"content": content, "tool_calls": []}


def tool_call(args: dict[str, Any], call_id: str = "call_1", name: str = "count_incidents") -> dict[str, Any]:
    return {"content": None, "tool_calls": [{"id": call_id, "name": name, "arguments": json.dumps(args)}]}
