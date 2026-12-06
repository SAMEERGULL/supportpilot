# SupportPilot

An AI support agent for SaaS companies: answers customer questions from the company's docs with cited sources, and asks a human to approve any action that changes something (refunds, plan changes).

**Status: Phase 2 (streaming chat UI with clickable citations).** See the roadmap below.

![SupportPilot chat UI](docs/chat-ui.png)

All sample content is for a fictional company ("Northwind Cloud") -- no real company data.

## Run it

Backend (terminal 1):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Frontend (terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173, click a suggested question, and watch the answer stream in. Click a
numbered citation badge to jump to (and highlight) the source passage it came from. You can also
upload your own `.md` / `.txt` files from the sidebar and ask about them.

**Works with no API key** -- without one, the answer is the best-matching passage from the docs
(clearly labelled). For real LLM answers with inline `[1]` citations, add a free Groq key:
`cp backend/.env.example backend/.env`, paste the key (https://console.groq.com/keys), restart uvicorn.

Run the backend tests:

```bash
cd backend && python -m pytest -q
```

## API

| Endpoint | Purpose |
|---|---|
| `GET /health` | liveness check |
| `GET /documents`, `POST /documents` | list / upload `.md` and `.txt` documents |
| `POST /chat` | one-shot answer + sources (JSON) |
| `POST /chat/stream` | same, streamed as Server-Sent Events: `sources` -> `token`... -> `done` (or `error`) |

Every answer reports its `mode`: `llm`, `extractive` (no API key), or `no_answer` (nothing relevant in the docs).
Interactive docs: http://localhost:8000/docs

## How retrieval works (and its limits)

Docs are split into chunks (paragraphs; bullet lists become one chunk per bullet with the list's
intro sentence attached), indexed with TF-IDF, and the top 3 chunks are sent to the LLM with an
instruction to answer only from them and cite `[n]`. If nothing scores above a relevance threshold,
the system says it couldn't find the answer and does **not** call the LLM.

Known limitation: TF-IDF is keyword-based, so questions that use different words than the docs can miss.
A small query-expansion table patches "cost" vs "pricing" for now; embedding-based retrieval is the planned fix.

## Roadmap

- [x] Phase 0: skeleton + synthetic docs
- [x] Phase 1: RAG backend with source citations
- [x] Phase 2: chat UI with streaming and citations
- [ ] Phase 1b: embedding-based retrieval (replaces the query-expansion stopgap)
- [ ] Phase 3: approval-gated actions + admin approval queue
- [ ] Phase 4: multi-tenant workspaces
- [ ] Phase 5: evals + trace viewer
- [ ] Phase 6: MCP server for the action tools
- [ ] Phase 7: deploy + demo
