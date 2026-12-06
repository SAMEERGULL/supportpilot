# SupportPilot

An AI support agent for SaaS companies: answers customer questions from the company's docs with cited sources, and asks a human to approve any action that changes something (refunds, plan changes).

**Status: Phase 1 (RAG backend with cited sources).** See the roadmap below.

All sample content is for a fictional company ("Northwind Cloud") -- no real company data.

## Run it

Backend (terminal 1):

```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Check http://localhost:8000/health -- you should see `{"status":"ok",...}`.

Ask a question (works with no API key -- returns the best-matching passage):

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' \
  -d '{"question":"How much does the Pro plan cost?"}'
```

For real LLM answers with inline `[1]` citations, add a free Groq key:
`cp .env.example .env`, paste the key (https://console.groq.com/keys), restart uvicorn.
The response `mode` field tells you which path ran: `llm`, `extractive`, or `no_answer`.

Interactive API docs: http://localhost:8000/docs (try `POST /documents` to upload your own .md/.txt).

Run the tests:

```bash
cd backend && python -m pytest -q
```

## How retrieval works (and its limits)

Docs are split into chunks (paragraphs; bullet lists become one chunk per bullet with the list's
intro sentence attached), indexed with TF-IDF, and the top 3 chunks are sent to the LLM with an
instruction to answer only from them and cite `[n]`. If nothing scores above a relevance threshold,
the system says it couldn't find the answer and does **not** call the LLM.

Known limitation: TF-IDF is keyword-based, so questions that use different words than the docs can miss.
A small query-expansion table patches "cost" vs "pricing" for now; embedding-based retrieval is the planned fix.

Frontend (terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 -- the page should say "backend ok (phase 0)".

## Roadmap

- [x] Phase 0: skeleton + synthetic docs
- [x] Phase 1: RAG backend with source citations
- [ ] Phase 1b: embedding-based retrieval (replaces the query-expansion stopgap)
- [ ] Phase 2: chat UI with streaming and citations
- [ ] Phase 3: approval-gated actions + admin approval queue
- [ ] Phase 4: multi-tenant workspaces
- [ ] Phase 5: evals + trace viewer
- [ ] Phase 6: MCP server for the action tools
- [ ] Phase 7: deploy + demo
