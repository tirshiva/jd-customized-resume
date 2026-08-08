# Agentic ATS Architecture

This document explains the modular backend architecture used for ATS compatibility analysis and resume customization.

## Goals

- Keep API handlers thin and focused on transport concerns.
- Keep scoring logic deterministic and testable.
- Support both local and API-based LLM providers without changing business code.
- Enable agentic orchestration through LangGraph while preserving a stable fallback path.

## High-level components

- FastAPI transport layer:
  - `backend/app/api/v1/customize.py`
  - Handles auth, request validation, and orchestration trigger.
- Agent runtime layer:
  - `backend/app/agents/orchestrator.py` (classic runtime)
  - `backend/app/agents/langgraph_workflow.py` (LangGraph nodes + state)
  - `backend/app/agents/langgraph_orchestrator.py` (runtime selector/fallback)
- ATS enrichment layer:
  - `backend/app/services/ats_enrichment.py`
  - Composes semantic similarity + deterministic ATS scoring + suggestion generation.
- ATS deterministic engine:
  - `backend/app/services/ats_scoring.py`
  - Transparent score components and evidence extraction.
- LLM/embedding provider layer:
  - `backend/app/llm/base.py`
  - `backend/app/llm/factory.py`
  - `backend/app/llm/providers/{openai,azure,ollama}.py`

## Execution flow

1. API receives `POST /api/v1/customize`.
2. Resume source is resolved (explicit resume, inline text, or user default).
3. Agent runtime executes core analysis:
   - Analyze JD
   - Retrieve context
   - Analyze skill gaps
4. `ATSEnrichmentService` computes:
   - Semantic similarity
   - ATS score and role-match score
   - Confidence and component breakdown
   - Suggestions with LLM fallback
5. Final payload is persisted in `analysis_json` and returned.

## LangGraph workflow design

LangGraph state (`ATSAgentState`) tracks:

- Job entity
- Resume text
- JD analysis output
- Retrieved context
- Skill gaps
- Agent trace

Nodes are intentionally small and single-purpose:

- `analyze_jd`
- `retrieve_context`
- `analyze_skill_gaps`
- `finalize`

This makes it safe to evolve into richer agentic behaviors (branching, retries, tool nodes) without changing API contracts.

## Provider strategy

### Local runtime (Ollama)

- `LLM_PROVIDER=ollama`
- `EMBEDDING_PROVIDER=ollama`
- `OLLAMA_BASE_URL`, `OLLAMA_MODEL`, `OLLAMA_EMBEDDING_MODEL`

### API runtime (OpenAI/Azure)

- `LLM_PROVIDER=openai|azure`
- `EMBEDDING_PROVIDER=openai|azure`
- Set keys/deployments in `.env`

### Fallback behavior

If provider initialization or calls fail:

- JD analysis falls back to deterministic extraction.
- Embeddings fall back to deterministic pseudo-embeddings.
- Suggestions fall back to rule-based guidance.

This keeps development and demos usable without external dependencies.

## Runtime switching

Set runtime in `.env`:

```env
AGENT_RUNTIME=langgraph
```

Supported values:

- `classic`
- `langgraph`

If LangGraph runtime errors, the system falls back to classic orchestrator for resilience.
