# Sentinel

Sentinel is an AI-powered agent that diagnoses CI test failures (Python + pytest) using evidence-based reasoning via a LangGraph state machine, then takes a bounded, safe action: proposing a source fix for regressions, flagging stale tests for mandatory human approval, or escalating environment and flaky issues.

View evaluation findings and benchmarks: [EVAL_RESULTS.md](EVAL_RESULTS.md)

## Architecture & Components

- **LangGraph State Machine (`backend/app/graph/`)**: Orchestrates flakiness probing, git evidence gathering, base-commit (`HEAD~1`) verification, deterministic rules, LLM classification, fix/test-update proposal, and human-in-the-loop interrupts (`PostgresSaver`).
- **Docker Sandbox (`backend/app/sandbox/`)**: Executes pytest reruns in isolated, ephemeral containers (`--network none`, read-only rootfs and repo mount, dropped capabilities, non-root user, memory/CPU/PID limits).
- **FastAPI Backend (`backend/app/main.py`)**: Exposes Bearer-token-protected endpoints (`POST /analyze`, `GET /runs/{run_id}`, `POST /approve/{run_id}`) and public `GET /health`.
- **Next.js Frontend (`frontend/`)**: Provides `/analyze`, `/runs/[id]`, and `/approve/[id]` views for triggering runs, inspecting evidence, and approving/rejecting proposed test updates.
- **PostgreSQL (`docker-compose.yml`)**: Persists run records, evidence, classifications, human decisions, and LangGraph checkpoints.

## Tech Stack

- **Backend**: Python 3.11+, FastAPI, LangGraph, SQLAlchemy, PostgreSQL, Docker SDK, OpenAI SDK (via OpenRouter)
- **Frontend**: Next.js 16, React 19, TypeScript, Tailwind CSS

## Prerequisites

- Python 3.11+
- Node.js 20+ & npm
- Docker Desktop / Docker Engine
- An [OpenRouter](https://openrouter.ai/) API key

## Installation & Setup

### 1. Start PostgreSQL

```bash
docker compose up -d
```

> **Security Note:** `docker-compose.yml` binds PostgreSQL strictly to `127.0.0.1:5432` and uses `sentinel`/`sentinel` as local development defaults. Always override `POSTGRES_USER`, `POSTGRES_PASSWORD`, and `POSTGRES_DB` via environment variables outside local development.

### 2. Build the Sandbox Docker Image

```bash
docker build -t sentinel-sandbox:latest -f backend/app/sandbox/Dockerfile.sandbox backend/app/sandbox/
```

### 3. Configure & Run the Backend

```bash
cd backend
cp .env.example .env
```

Edit `backend/.env` and set:
- `OPENROUTER_API_KEY`: Your OpenRouter API key.
- `API_AUTH_TOKEN`: A strong random Bearer token (e.g., generated via `python -c "import secrets; print(secrets.token_urlsafe(32))"`).
- `ALLOWED_REPOS_ROOT`: Absolute or backend-relative root directory containing repositories Sentinel is permitted to analyze (e.g., `./app/eval/scenarios`).
- `CORS_ALLOWED_ORIGINS`: Comma-separated allowed frontend origins (default `http://localhost:3000`).

Install dependencies, initialize the database, and start the API:

```bash
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.db.init_db
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Verify health:

```bash
curl http://127.0.0.1:8000/health
# {"status":"ok"}
```

### 4. Configure & Run the Frontend

```bash
cd frontend
cp .env.local.example .env.local
```

Edit `frontend/.env.local` so `SENTINEL_API_AUTH_TOKEN` matches `API_AUTH_TOKEN` in `backend/.env`, and `SENTINEL_API_BASE_URL` points to your backend (default `http://127.0.0.1:8000`). Both are server-only variables used by Next.js API Route Handlers (`/api/*`) and are never exposed in browser JavaScript.

```bash
npm install
npm run dev
```

Open `http://localhost:3000`.

### Running the Backend in Docker (Optional)

Use a dedicated Docker bridge network (never `--network host`) so the backend container can reach Postgres safely:

```bash
cd backend
docker build -t sentinel-backend .
docker run --rm -p 127.0.0.1:8000:8000 --env-file .env --network sentinel_default sentinel-backend
```

(Ensure `DATABASE_URL` points to the `postgres` service hostname when running inside the Compose network.)

## Running Tests & Evaluations

### Backend Unit & Security Tests

```bash
cd backend
python -m pytest tests -q
```

### Frontend Lint & Build

```bash
cd frontend
npm run lint
npm run build
```

### Evaluation Suite

Scenario repositories are generated locally so nested `.git` directories are not committed:

```bash
cd backend
python -m app.eval.scenarios.build_scenarios
python -m app.eval.scenarios.generate_scenarios
python -m app.eval.run_eval
```

## Security Model & Limitations

- **Authentication**: All mutating and data-reading backend endpoints (`POST /analyze`, `GET /runs/{run_id}`, `POST /approve/{run_id}`) require `Authorization: Bearer <API_AUTH_TOKEN>`. Endpoints fail closed (HTTP 401) if `API_AUTH_TOKEN` is unset or invalid. The Next.js frontend proxies requests through server-side Route Handlers (`/api/analyze`, `/api/runs/[id]`, `/api/approve/[id]`) using `SENTINEL_API_AUTH_TOKEN`, so the secret token is never embedded in browser JavaScript. For multi-user production deployments, add user authentication (e.g., OAuth/session cookies) in front of the Next.js proxy.
- **Path Confinement**: `repo_path` is strictly confined to `ALLOWED_REPOS_ROOT`, and all diff/test/LLM-proposed file paths are validated against traversal (`..`), absolute paths, and symlink escapes.
- **Sandbox Isolation**: Test reruns execute in ephemeral containers with `--network none`, `read_only=True`, dropped Linux capabilities (`cap_drop=["ALL"]`), `no-new-privileges`, non-root user, and memory/CPU/PID limits.
