# Sentinel Execution Flow

This document maps out the system's entry points and their call chains (Part A), and maintains a running log of AI-driven coding changes (Part B).

## Part A: Static Map (Entry Points & Call Chains)

### 1. Web API (FastAPI)
**Entry Point:** `main.py`
- `FastAPI()` app initialization
- `GET /health` -> Returns `{"status": "ok"}`
- *(Future Phases will add POST /analyze, GET /runs/{id}, POST /approve/{id})*

### 2. Evaluation Runner
**Entry Point:** `python -m app.eval.run_eval`
- Initializes 17 evaluation scenarios
- Iterates over each scenario:
  - Computes `current_diff` via git
  - Runs `flakiness_prober_node` -> Updates state with rerun results
  - Runs `evidence_gatherer_node` -> Updates state with git history and diff analysis
  - Runs `classifier_node` -> Updates state with classification, confidence, reasoning
- Computes overall accuracy and confusion matrix
- Saves results to `eval_results.json`

### 3. Manual Sandbox Testing
**Entry Point:** `python -m app.sandbox.manual_test <repo> <test> --n <reruns>`
- Instantiates `SandboxRunner` (Docker Python SDK)
- Runs `run_once()` N times:
  - Starts ephemeral `sentinel-sandbox:latest` container
  - Executes pytest command with `working_dir="/repo"`
  - Normalizes test paths (Windows backslashes to forward slashes)
- Aggregates and prints `RerunResult` dictionaries

### 4. Manual Git Evidence Testing
**Entry Point:** `python -m app.git.manual_test <repo> <test> <diff_file>`
- Calls `gather_evidence()`:
  - Determines if diff touches the test file
  - Identifies `source_files` from diff
  - Calls `get_recent_commits()` for the test file
  - Calls `get_recent_commits()` for each source file
- Returns populated `GitEvidence` TypedDict

### 5. Manual Reporter Testing (Phase 6)
**Entry Point:** `python -m app.agents.manual_test_reporters`
- Prepares dummy `SentinelState` for a Flaky or Environment failure
- Calls `flaky_reporter_node(state)` or `environment_reporter_node(state)`
- Populates `final_report` field in state with formatted human-readable output

*(Note: The main LangGraph orchestration via `app/graph/graph.py` will be added in Phase 8.)*

---

## Part B: AI Change Log

*Format: YYYY-MM-DD | Files Changed | Description | Decision Link*

- 2026-08-11 | `decisions.md`, `execution-flow.md` | Created initial documentation files based on Phase 1-6 context handoff. | N/A
- 2026-08-11 | `backend/.env` | Pinned `CLASSIFIER_MODEL` to `google/gemma-4-31b-it:free` after `llama-3.3-70b` was delisted. | Phase 5
- 2026-08-11 | `flaky_reporter.py`, `environment_reporter.py`, `manual_test_reporters.py` | Completed Phase 6 implementation (Flaky/Environment reporter nodes). | Phase 6
- 2026-08-11 | `test_update_proposer.py` | Implemented Phase 7 Test Update Proposer node for STALE_TEST human approval routing. | Phase 7
- 2026-08-11 | `graph.py`, `stubs.py`, `manual_test_graph.py` | Built Phase 8 LangGraph StateGraph topology with UI/verifier stubs and tested the routing logic. | Phase 8
- 2026-08-11 | `schemas.py`, `execution.py`, `main.py` | Built Phase 9 FastAPI endpoints (`/analyze`, `/runs`, `/approve`) and wired them to execute the LangGraph asynchronously via BackgroundTasks while persisting to Postgres. | Phase 9
- 2026-08-11 | `graph.py`, `execution.py`, `main.py`, `schemas.py`, `config.py` | Addressed Phase 9 gaps: Integrated Postgres checkpointer to genuinely pause execution at `human_approval_node`, fixed API models, added `MAX_RETRIES` config, and enhanced `GET /runs/{id}`. | Phase 9 (Revised)
- 2026-08-11 | `frontend/` | Phase 11: Frontend Scaffold & Analyze UI. Initialized Next.js project. Created `/analyze` route with Trigger Form and Progress Watcher polling `GET /runs/{id}`. | Phase 11
- 2026-08-11 | `frontend/lib/types.ts`, `frontend/lib/api.ts` | Phase 11 gap fixes: Shared `RunDetail` type and API client. Verified error handling visually with a dead backend. | Phase 11
- 2026-08-11 | `models.py`, `schemas.py` | Phase 12: Added `error` and `final_report` columns to the database via explicit ALTER TABLE migration. Updated frontend and backend to support `current_diff` and `stack_trace`. Resolved DB schema gap where past run data was silently lost. | Phase 12
- 2026-08-11 | `frontend/app/approve/[id]/page.tsx`, `frontend/lib/api.ts` | Phase 13: Implemented `/approve/[id]` page, `approveRun` function. Verified UI properly delegates human decisions back to backend via DB checks. | Phase 13
- 2026-08-11 | `backend/app/eval/baselines/baseline_v2_pinned.json` | Item 1: Established trustworthy baseline evaluating all 17 scenarios with pinned `llama-3.3-70b-instruct` model. | N/A