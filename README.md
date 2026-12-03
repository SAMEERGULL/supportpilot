# SupportPilot

An AI support agent for SaaS companies: answers customer questions from the company's docs with cited sources, and asks a human to approve any action that changes something (refunds, plan changes).

**Status: Phase 0 (skeleton).** See the roadmap below.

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

Frontend (terminal 2):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 -- the page should say "backend ok (phase 0)".

## Roadmap

- [x] Phase 0: skeleton + synthetic docs
- [ ] Phase 1: RAG backend with source citations
- [ ] Phase 2: chat UI with streaming and citations
- [ ] Phase 3: approval-gated actions + admin approval queue
- [ ] Phase 4: multi-tenant workspaces
- [ ] Phase 5: evals + trace viewer
- [ ] Phase 6: MCP server for the action tools
- [ ] Phase 7: deploy + demo
