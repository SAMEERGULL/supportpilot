"""SupportPilot backend.

Phase 1: RAG over the document store, answers returned with cited sources.
Phase 2: streaming chat over Server-Sent Events.
Later phases add: approval-gated actions (3), multi-tenancy (4),
evals/traces (5), MCP (6).
"""
import json
from contextlib import asynccontextmanager

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

load_dotenv()

from .llm import answer_question, stream_answer  # noqa: E402  (after load_dotenv so env is set)
from .rag import store  # noqa: E402


@asynccontextmanager
async def lifespan(app: FastAPI):
    store.load_dir()
    yield


app = FastAPI(title="SupportPilot", version="0.2.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


def _public_sources(sources: list[dict]) -> list[dict]:
    return [
        {
            "id": i,
            "title": s["title"],
            "doc_name": s["doc_name"],
            "snippet": s["text"][:300],
            "score": s["score"],
        }
        for i, s in enumerate(sources, start=1)
    ]


@app.get("/health")
def health():
    return {"status": "ok", "service": "supportpilot", "phase": 2}


@app.get("/documents")
def list_documents():
    return {"documents": store.list_documents()}


@app.post("/documents")
async def upload_document(file: UploadFile = File(...)):
    name = file.filename or ""
    if not name.endswith((".md", ".txt")):
        raise HTTPException(400, "Only .md and .txt files are supported for now.")
    raw = await file.read()
    if len(raw) > 200_000:
        raise HTTPException(413, "File too large (limit 200 KB).")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise HTTPException(400, "File must be UTF-8 text.")
    chunks = store.add_document(name, text)
    return {"name": name, "chunks": chunks}


@app.post("/chat")
def chat(req: ChatRequest):
    sources = store.search(req.question, k=3)
    try:
        result = answer_question(req.question, sources)
    except httpx.HTTPError as exc:
        raise HTTPException(502, f"LLM provider error: {exc.__class__.__name__}")
    return {
        "answer": result["answer"],
        "mode": result["mode"],
        "sources": _public_sources(sources),
    }


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    """Server-Sent Events: `sources` first, then `token`s, then `done` (or `error`)."""
    sources = store.search(req.question, k=3)

    def events():
        mode, pieces = stream_answer(req.question, sources)
        yield _sse("sources", {"mode": mode, "sources": _public_sources(sources)})
        try:
            for piece in pieces:
                yield _sse("token", {"text": piece})
        except httpx.HTTPError as exc:
            # Headers are already sent, so report the failure in-band.
            yield _sse("error", {"message": f"LLM provider error: {exc.__class__.__name__}"})
            return
        yield _sse("done", {})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
