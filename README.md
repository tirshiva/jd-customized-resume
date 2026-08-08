# Resume AI

Modular ATS and resume analysis service built with FastAPI, LangGraph, and pluggable LLM providers (Ollama, OpenAI, Azure OpenAI).

Core capabilities:

- **JD analysis** — structured extraction of skills, keywords, and requirements
- **RAG retrieval** — pgvector-backed search over indexed resumes and job descriptions
- **Gap analysis** — present / partial / missing skill mapping
- **ATS compatibility scoring** — deterministic component-based scoring with confidence metadata
- **Agentic orchestration** — runtime-selectable `classic` orchestrator or LangGraph workflow
- **LaTeX generation** — tailored resume source with PDF preview (optional)
- **MCP workflows** — approval-gated connectors for email, calendar, and job portals

## Architecture

```mermaid
flowchart LR
  UI[React UI] --> API[FastAPI]
  API --> Agent[Agent Runtime Selector]
  Agent --> Classic[Classic Orchestrator]
  Agent --> LG[LangGraph Workflow]
  LG --> N1[Analyze JD]
  LG --> N2[Retrieve Context]
  LG --> N3[Analyze Skill Gaps]
  LG --> N4[Finalize State]
  Agent --> RAG[RAG Service]
  Agent --> LLM[LLM Provider Layer]
  Agent --> LaTeX[LaTeX Compiler]
  API --> MCP[MCP Registry]
  RAG --> PG[(PostgreSQL + pgvector)]
```

### Agent pipeline

1. Analyze job description (LLM JSON extraction)
2. Retrieve relevant achievements via embedding search
3. Compute skill gaps against resume + RAG context
4. Compute semantic similarity and ATS component score breakdown
5. Generate ATS-focused suggestions (LLM with deterministic fallback)
6. Generate tailored LaTeX (LLM or Jinja fallback)
7. Compile PDF (`pdflatex` / `tectonic`, with placeholder fallback)

### LLM provider layer

Both generation and embeddings are provider-agnostic through factory-based adapters:

- `openai`
- `azure`
- `ollama` (local)

Switch providers via environment variables:

```env
LLM_PROVIDER=ollama
EMBEDDING_PROVIDER=ollama
OLLAMA_BASE_URL=http://localhost:11434
OLLAMA_MODEL=mistral
OLLAMA_EMBEDDING_MODEL=nomic-embed-text

# Or use API providers:
# LLM_PROVIDER=openai
# EMBEDDING_PROVIDER=openai
```

Switch agent runtime:

```env
AGENT_RUNTIME=langgraph   # classic | langgraph
```

## Quick start

### 1. Infrastructure

```bash
cp .env.example .env
docker compose up -d
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

For OpenAI or Azure, set provider credentials in `.env`. For Ollama, ensure local runtime is available:

```bash
ollama serve
ollama pull mistral
ollama pull nomic-embed-text
```

Without provider access, deterministic fallbacks keep ATS scoring and pipeline behavior available.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173

## API (Phase 1)

| Endpoint | Description |
|----------|-------------|
| `POST /api/v1/documents` | Index resume or JD for RAG |
| `POST /api/v1/documents/search` | Semantic search |
| `POST /api/v1/customize` | Run ATS analysis pipeline (classic or LangGraph runtime) |
| `GET /api/v1/customize/{id}` | Job result + gaps + LaTeX |
| `GET /api/v1/customize/{id}/pdf` | PDF preview/download |
| `GET /api/v1/mcp/connectors` | List MCP connectors |
| `POST /api/v1/mcp/jobs/{id}/actions` | Approval-gated workflow action |

## MCP connectors (Phase 1)

Connectors are **disabled by default**. Enable in `.env`:

```env
MCP_CONNECTORS_ENABLED=true
MCP_EMAIL_ENABLED=true
MCP_CALENDAR_ENABLED=true
MCP_JOB_PORTALS_ENABLED=true
```

All external actions require `approved: true` in the API payload. Phase 1 ships stub implementations ready to swap for real MCP servers (Gmail, Google Calendar, LinkedIn/Indeed APIs).

## Future scope (not in Phase 1)

- Multi-resume versioning and A/B scoring
- Live MCP server adapters (OAuth token vault)
- Async job queue workers via Redis
- MinIO artifact storage for compiled PDFs
- Cover letter and outreach email co-generation
- Application tracking dashboard

## Project layout

```
backend/app/
  agents/orchestrator.py        # Classic multi-step orchestrator
  agents/langgraph_workflow.py  # LangGraph state graph and nodes
  agents/langgraph_orchestrator.py
  services/ats_enrichment.py    # Semantic + ATS scoring composition
  services/ats_scoring.py       # Deterministic ATS scoring engine
  rag/                     # Chunking, embeddings, search
  latex/                   # Templates + PDF compile
  mcp/                     # Connector registry
  api/v1/                  # REST endpoints
frontend/src/              # React UI
```

## LaTeX requirements

For real PDF compilation, install one of:

- TeX Live (`pdflatex`)
- [Tectonic](https://tectonic-typesetting.github.io/)

Without a compiler, a minimal placeholder PDF is generated so the preview flow still works.
