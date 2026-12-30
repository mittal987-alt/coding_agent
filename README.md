# AI Software Engineer

An AI coding assistant with a Next.js frontend and a FastAPI backend. The
backend contains the REST API, model-provider adapters, LangGraph workflow
code, retrieval and memory modules, SQLAlchemy models, and Alembic migrations.

## Status

| Feature | Status (Working / Partial / Planned) | Notes |
|---|---|---|
| MCP | Working | Per-project MCP server config & tool discovery (`/api/v1/projects/{id}/mcp-servers` & `/discover`), `ProjectSettingsModal` UI, and `AgentToolset` / `CoderLoop` execution integration are wired. |
| Qdrant hybrid search | Partial | Hybrid retrieval and FAISS vector search exist; a Qdrant-backed search path is not wired. |
| React Flow graph | Working | Interactive `@xyflow/react` pipeline visualizer in `GraphVisualizer.tsx`, wired into the workspace toolbar and Command Palette with live SSE status updates and inline HITL approval. |
| Docker sandbox | Partial | Docker container and execution helpers exist; the standalone executor is behind an optional Compose profile and is not part of default startup. |
| Workspace snapshots | Working | `SnapshotManager`, SHA-256 integrity checks, tar.gz storage, safe restore engine, `/api/v1/projects/{id}/snapshots` endpoints, and `SnapshotsModal` UI are implemented. |
| Agent memory | Working | Per-project session memory endpoints under `/api/v1/memory/session/{project_id}` and `AgentMemoryPanel` UI are wired into the workspace. |

## Architecture and directory structure

```text
backend/
  app/
    agents/       Agent implementations
    api/          HTTP API package and schemas (active routes in v1/)
    bootstrap/    Application startup and dependency container
    coding/       Coding configuration
    core/         Shared configuration and infrastructure
    database/     Database engine and session support
    embeddings/   Embedding providers and vector stores
    events/       Application events and WebSocket support
    git/          Git operations
    graph/        Workflow state, nodes, and definitions
    indexers/     Repository indexing
    llm/          Provider adapters and routing
    mcp/          MCP client and transport modules
    memory/       Conversation and vector memory
    models/       SQLAlchemy models
    parser/       Source parsing and symbol extraction
    planning/     Plan decomposition
    prompts/      Prompt templates
    repositories/ Data access
    response/     Response handling
    retrieval/    Repository search and ranking
    review/       Code review support
    sandbox/      Sandbox, Docker, snapshot, and monitoring modules
    schema/       Data schemas
    services/     Application services
    terminal/     Interactive terminal and WebSocket handlers
    testing/      Test execution helpers
    tests/        Application tests
    tools/        Agent tools, including Docker and terminal tools
    utils/        Shared utilities
  _legacy/
    api_routes/   Quarantined, unmounted legacy API
  alembic/        Database migration environment and revisions
  main.py         Uvicorn application entry point
  requirements.txt
frontend/
  app/            Next.js App Router pages and routes
  components/     React UI components
  lib/            Shared API client and utilities
  public/         Static assets
  services/       API and workflow stream clients
deployment/
  compose/         Docker Compose configurations
  docker/          Backend, frontend, worker, and sandbox Dockerfiles
  github-actions/  CI workflows
  helm/            Helm charts
  kubernetes/      Kubernetes manifests
  nginx/           Reverse proxy configuration
  terraform/       Terraform configuration
```

The active backend entry point is `backend/main.py`; it mounts the API router
under `/api/v1` and the terminal WebSocket router separately. The frontend is a
Next.js App Router application. PostgreSQL is accessed through SQLAlchemy and
Alembic. Redis, Qdrant, and Ollama are available as Compose services. Model
calls are made through the provider modules under
`backend/app/llm/providers/`.

## Roadmap

These are planned capabilities, not claims about the current implementation:

- Add a Qdrant-backed dense retrieval path to the existing hybrid search.
- Build a React Flow workflow graph interface.
- Implement end-to-end workspace snapshot creation and restoration.

## Prerequisites

- Python 3.12
- Node.js 22 and npm
- Docker Desktop with the Docker Compose plugin for the container workflow
- PostgreSQL for database-backed API features and migrations
- An API key for a configured hosted model provider, or a separately running
  Ollama instance and an already available model

The application does not automatically download Ollama models.

## Configuration

Create `backend/.env` using `backend/.env.example` as a reference. Keep actual
credentials in your private local environment file; do not commit it.

Important settings:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | SQLAlchemy database URL. PostgreSQL is used by the migrations. |
| `REDIS_URL` | Optional Redis URL for cache/queue integrations. |
| `VECTOR_DB_URL` | Optional Qdrant endpoint. |
| `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `MISTRAL_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY` | Optional provider credentials. Configure the provider used by the application. |
| `OLLAMA_HOST`, `DEFAULT_LLM`, `ENABLE_LOCAL_MODELS` | Optional Ollama and local-model configuration. |
| `HOST`, `PORT`, `ENVIRONMENT`, `DEBUG` | Backend server settings. |
| `ALLOWED_ORIGINS` | JSON array of browser origins allowed by CORS. |
| `LANGCHAIN_API_KEY`, `LANGCHAIN_TRACING_V2`, `LANGCHAIN_PROJECT` | Optional LangSmith tracing configuration. |

The Compose development stack supplies internal PostgreSQL, Redis, and Qdrant
URLs to the backend. For direct local frontend-to-backend requests, set
`NEXT_PUBLIC_API_URL` in `frontend/.env.local` to the backend API base URL and
`NEXT_PUBLIC_WS_URL` to its WebSocket base URL.

## Local development

### Backend

Start PostgreSQL and configure `DATABASE_URL` before applying migrations. One
way to start the local dependencies is the Compose workflow below; then run:

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python main.py
```

The local backend listens on `http://localhost:8080` by default, as set by
`backend/.env.example` and `main.py`'s settings. The
`requirements.txt` currently includes optional model, retrieval, and platform
packages as well as the API dependencies.

### Frontend

In a separate terminal:

```powershell
cd frontend
npm ci
npm run dev
```

The frontend runs at `http://localhost:3000`. For the local backend port, set
`NEXT_PUBLIC_API_URL=http://localhost:8080/api/v1` and
`NEXT_PUBLIC_WS_URL=ws://localhost:8080` in `frontend/.env.local`.

Available frontend checks:

```powershell
npm run lint
npx tsc --noEmit
npm run build
```

## Docker Compose

The default development stack is in `deployment/compose/docker-compose.yml`.
It starts the backend, frontend, PostgreSQL, Redis, Qdrant, Ollama, and Nginx.
The Compose file reads `backend/.env`; create that file before starting the
stack if it is not already present.

From the repository root:

```powershell
docker compose -f deployment/compose/docker-compose.yml config
docker compose -f deployment/compose/docker-compose.yml up --build
```

Apply the schema after the database is healthy:

```powershell
docker compose -f deployment/compose/docker-compose.yml exec backend alembic upgrade head
```

Docker Compose publishes these host ports (the Compose backend port is
configured separately from the direct local default of 8080):

| Service | Compose host URL |
| --- | --- |
| Frontend | `http://localhost:3000` |
| Backend API | `http://localhost:8000` |
| Backend API docs | `http://localhost:8000/docs` |
| Nginx proxy | `http://localhost/` |
| PostgreSQL | `localhost:5432` |
| Redis | `localhost:6379` |
| Qdrant | `http://localhost:6333` |

The worker and standalone code-executor services are behind the `worker` and
`sandbox` Compose profiles because their referenced worker/executor files or
dependencies are incomplete in this checkout. Enabling those profiles is not
part of the supported default startup.

## Health checks

The backend exposes:

- `GET /health` — process status, version, and timestamp
- `GET /health/live` (also `/live`) — liveness
- `GET /health/ready` (also `/ready`) — readiness; returns HTTP 503 if the
  database is not configured or cannot be reached
- `GET /api/v1/health` — API health resource

Direct local startup defaults to `http://localhost:8080`; Docker Compose maps
the backend to `http://localhost:8000` according to its Compose configuration.

## Migrations

Run Alembic from `backend/` after setting `DATABASE_URL`:

```powershell
alembic history
alembic upgrade head
alembic downgrade -1
```

The checked-in migration chain has one head. Applying or downgrading a
migration changes the target database; verify the configured URL before
running those commands.

## Troubleshooting and known limitations

- **Database connection or migration errors:** confirm that `DATABASE_URL`
  points to a reachable PostgreSQL instance and that the database exists.
- **Frontend requests fail locally:** check `NEXT_PUBLIC_API_URL`, CORS
  `ALLOWED_ORIGINS`, and the backend port. Restart Next.js after changing
  frontend environment variables.
- **Model calls fail:** configure the matching provider key, or explicitly
  enable and configure a local provider. No model is downloaded automatically.
- **Compose worker/sandbox profiles:** these remain disabled by default because
  the referenced runtime modules/dependencies need repair.
- **Frontend lint:** ESLint passes with 0 errors (2 remaining `<img>` warnings for user-uploaded chat images).
- **Optional backend integrations:** package-wide Python compilation succeeds,
  but Pylance reports unresolved optional imports used by some non-entry-point
  modules. Those optional integrations have not been installed or runtime
  tested as part of this stabilization.
- **Backend unit suite:** `pytest tests/unit app/tests` passes with 137 passing
  tests against the isolated SQLite test fixture.
- **Production/monitoring Compose:** the production file requires a private
  `backend/.env.production` and `POSTGRES_PASSWORD`; that file is not included.
  The monitoring Compose file references configuration mounts absent from this
  checkout, so configuration parsing alone does not certify those containers
  can start.
- **Database migration application:** requires a reachable PostgreSQL
  database and mutates it. Migration history and read-only schema drift
  validation were run; no migration was applied.

This documentation describes the current Stage 1 stabilization scope; it
does not claim that incomplete optional integrations are production-ready.
