"""SupportPilot backend -- Phase 0 skeleton.

Later phases add: RAG over uploaded docs (1), streaming chat (2),
approval-gated actions (3), multi-tenancy (4), evals/traces (5), MCP (6).
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI(title="SupportPilot", version="0.0.1")

# Vite dev server runs on 5173 by default.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "supportpilot", "phase": 0}
