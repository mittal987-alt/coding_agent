# 🤖 AI Software Engineer

> An autonomous, multi-agent AI coding assistant platform — featuring LangGraph orchestration, hybrid RAG retrieval, Monaco IDE, WebSocket terminal, and a full production-ready Kubernetes deployment.

---

## Status

| Feature | Status (Working / Partial / Planned) | Notes |
|---|---|---|
| MCP | Partial | Backend client and transports exist, but MCP is not integrated into the active API workflow. |
| Qdrant hybrid search | Partial | Hybrid retrieval and FAISS vector search exist; a Qdrant-backed search path is not wired. |
| React Flow graph | Planned | The frontend has no React Flow dependency or graph UI implementation. |

## ✨ Features

| | Feature | Description |
|---|---|---|
| 🧠 | **Multi-Agent Orchestration** | LangGraph-powered supervisor with specialist sub-agents: Coder, Planner, Evaluator, Tester, Reviewer |
| 🔎 | **Hybrid RAG Search** | Tree-sitter AST + Qdrant dense vectors + BM25 lexical search fused via Reciprocal Rank Fusion (RRF) |
| 💻 | **Monaco Web IDE** | VS Code-grade editor with syntax highlighting, diff preview, and real-time AI patch streaming |
| 🖥️ | **Live WebSocket Terminal** | Full interactive xterm.js terminal over WebSockets — run code, git commands, tests in-browser |
| 🛡️ | **Code Execution Sandbox** | Isolated Docker containers for safely running untrusted code snippets and test suites |
| 🔄 | **Git Integration** | AST diff generation, branch navigation, PR review — all inside the agent loop |
| 🔌 | **MCP Integration** | FastMCP client layer to connect external tools: GitHub PRs, Jira, Linear, Figma, DB inspectors |
| 📊 | **LangSmith Observability** | Built-in tracing for LLM token usage, latency, tool calls, and agent graph execution |
| ☸️ | **Kubernetes Ready** | Full production manifests: Deployments, StatefulSets, HPA, Ingress, Secrets, ConfigMaps |

---

## 🏗️ Architecture

```mermaid
graph TD
    Client["💻 Browser\n(Next.js 16 + Monaco + Xterm.js)"]
    Nginx["🌐 Nginx Reverse Proxy"]
    Backend["⚡ FastAPI + LangGraph Agents"]
    Worker["⚙️ Celery Worker"]
    Postgres[("🗄️ PostgreSQL")]
    Redis[("⚡ Redis — Broker + Cache")]
    Qdrant[("🔍 Qdrant Vector DB")]
    Sandbox["🛡️ Docker Sandbox"]
    LLMs["🧠 Gemini / Mistral / OpenAI / Ollama"]

    Client -->|HTTP / WebSocket / SSE| Nginx
    Nginx --> Backend
    Nginx --> Client
    Backend --> Postgres
    Backend --> Redis
    Backend --> Qdrant
    Backend --> LLMs
    Backend --> Worker
    Worker --> Sandbox
```

---

## 🛠️ Tech Stack

### Frontend
| | Tech |
|---|---|
| Framework | Next.js 16 (React 19, TypeScript) |
| Code Editor | Monaco Editor (`@monaco-editor/react`) |
| Terminal | Xterm.js (`xterm`, `xterm-addon-fit`) |
| Graph Visualization | React Flow (`@xyflow/react`) |
| Diff Viewer | `react-diff-viewer-continued` |
| State Management | Zustand + TanStack React Query |
| Styling | Tailwind CSS v4, Material UI, Lucide Icons |

### Backend
| | Tech |
|---|---|
| Framework | FastAPI (Uvicorn, Pydantic v2) |
| Agent Engine | LangGraph + LangChain + FastMCP |
| LLM Providers | Google Gemini, Mistral, OpenAI, Anthropic, Ollama |
| Database | PostgreSQL + SQLAlchemy 2.0 + Alembic |
| Vector DB | Qdrant + FAISS |
| Code Indexing | Tree-sitter AST parser |
| Task Queue | Celery + Redis |
| Observability | LangSmith |

### Infrastructure
| | Tech |
|---|---|
| Containers | Docker, Docker Compose |
| Orchestration | Kubernetes (Deployments, StatefulSets, HPA, Ingress) |
| Helm | Helm Charts |
| IaC | Terraform |
| Reverse Proxy | Nginx |
| CI/CD | GitHub Actions (10 workflows) |

---

## 📁 Project Structure

```
coding_assistaant/
├── backend/                    # FastAPI + AI Agent Engine
│   ├── app/
│   │   ├── agents/             # LangGraph agents (Supervisor, Coder, Planner, Evaluator, Tester)
│   │   ├── api/                # REST API v1 routes + SSE streaming
│   │   ├── coding/             # Line-diff patch engine + code refactoring
│   │   ├── database/           # SQLAlchemy models + sessions
│   │   ├── embeddings/         # Embedding models + vector store wrappers
│   │   ├── graph/              # LangGraph state, nodes, edges
│   │   ├── indexers/           # Tree-sitter AST code indexer
│   │   ├── llm/                # Unified LLM provider interfaces
│   │   ├── mcp/                # Model Context Protocol client
│   │   ├── memory/             # Conversation memory + LangGraph checkpointers
│   │   ├── retrieval/          # Hybrid search (Dense + BM25 + AST + RRF)
│   │   ├── sandbox/            # Docker code execution engine
│   │   └── terminal/           # WebSocket terminal server
│   ├── alembic/                # Database migrations
│   ├── main.py                 # App entry point
│   └── requirements.txt
│
├── frontend/                   # Next.js 16 Web UI
│   ├── app/                    # App Router pages + layouts
│   ├── components/             # Monaco, Xterm, React Flow, Diff Viewer components
│   ├── services/               # API + WebSocket client services
│   ├── lib/                    # Hooks + utilities
│   └── package.json
│
└── deployment/
    ├── compose/                # Docker Compose (dev, prod, monitoring)
    ├── docker/                 # Dockerfiles (backend, frontend, worker, sandbox, vectordb)
    ├── kubernetes/             # K8s manifests (12 files — full production setup)
    ├── github-actions/         # CI/CD workflows (10 pipelines)
    ├── helm/                   # Helm charts
    ├── terraform/              # Cloud IaC
    └── nginx/                  # Nginx reverse proxy config
```

---

## 🚀 Quick Start

### Prerequisites
- [Docker Desktop](https://www.docker.com/) with Docker Compose
- [Node.js 22+](https://nodejs.org/)
- [Python 3.12+](https://www.python.org/)

---

### Option A — Docker Compose (Fastest)

```bash
# 1. Clone
git clone https://github.com/your-username/coding_assistaant.git
cd coding_assistaant

# 2. Configure environment
cp backend/.env backend/.env.production
# Edit backend/.env.production with your API keys

# 3. Start all services
docker compose -f deployment/compose/docker-compose.yml up --build

# 4. Run DB migrations (first time only)
docker exec ai-backend alembic upgrade head
```

**Access:**
| Service | URL |
|---|---|
| Frontend UI | http://localhost:3000 |
| Backend API | http://localhost:8080 |
| Swagger Docs | http://localhost:8080/docs |

---

### Option B — Local Dev (Manual)

#### Backend
```bash
cd backend

# Create virtual environment
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # macOS/Linux

# Install dependencies
pip install -r requirements.txt

# Run DB migrations
alembic upgrade head

# Start server (runs on port 8080)
python main.py
```

#### Frontend
```bash
cd frontend

npm install
npm run dev   # Starts on http://localhost:3000
```

---

### Option C — Kubernetes (Local Docker Desktop)

```bash
# Apply all manifests in order
kubectl apply -f deployment/kubernetes/namespace.yaml
kubectl apply -f deployment/kubernetes/secrets.yaml
kubectl apply -f deployment/kubernetes/configmap.yaml
kubectl apply -f deployment/kubernetes/postgres.yaml
kubectl apply -f deployment/kubernetes/redis.yaml
kubectl apply -f deployment/kubernetes/qdrant.yaml
kubectl apply -f deployment/kubernetes/backend-deployment.yaml
kubectl apply -f deployment/kubernetes/frontend-deployment.yaml
kubectl apply -f deployment/kubernetes/ingress.yaml
kubectl apply -f deployment/kubernetes/hpa.yaml

# Verify all pods are running
kubectl get pods -n ai-platform
```

---

## ⚙️ Environment Variables

### Backend (`backend/.env`)

| Variable | Description | Example |
|---|---|---|
| `DEFAULT_LLM` | Primary LLM model | `gemini-3.6-flash` |
| `GEMINI_API_KEY` | Google Gemini API key | `AQ...` |
| `MISTRAL_API_KEY` | Mistral API key | `l4n...` |
| `OPENAI_API_KEY` | OpenAI API key | `sk-...` |
| `ANTHROPIC_API_KEY` | Anthropic API key | `sk-ant-...` |
| `TAVILY_API_KEY` | Tavily web search key | `tvly-...` |
| `OLLAMA_HOST` | Ollama local endpoint | `http://localhost:11434` |
| `OLLAMA_MODEL` | Ollama model name | `qwen2.5-coder:1.5b` |
| `DATABASE_URL` | PostgreSQL connection string | `postgresql+psycopg2://...` |
| `REDIS_URL` | Redis connection string | `redis://localhost:6379/0` |
| `PORT` | FastAPI server port | `8080` |

### Frontend (`frontend/.env.local`)

| Variable | Description | Default |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | Backend REST API URL | `http://localhost:8080/api/v1` |
| `NEXT_PUBLIC_WS_URL` | WebSocket endpoint | `ws://localhost:8080` |

---

## ☸️ Kubernetes Deployment Guide

### Kubernetes Manifests Overview

| File | Purpose |
|---|---|
| `namespace.yaml` | `ai-platform` namespace + resource quotas |
| `secrets.yaml` | API keys, DB credentials, JWT secrets |
| `configmap.yaml` | App config, Celery, Redis, Nginx settings |
| `backend-deployment.yaml` | FastAPI + RBAC + HPA + PDB |
| `frontend-deployment.yaml` | Next.js + service |
| `postgres.yaml` | PostgreSQL StatefulSet + PVC |
| `redis.yaml` | Redis StatefulSet + persistence |
| `qdrant.yaml` | Qdrant vector DB StatefulSet |
| `ingress.yaml` | Nginx Ingress + TLS (cert-manager) |
| `hpa.yaml` | Horizontal Pod Autoscaler |
| `uploads-pvc.yaml` | Persistent volume for file uploads |

### Update Secrets Before Deploying

Edit `deployment/kubernetes/secrets.yaml` with your real API keys, then:

```bash
kubectl apply -f deployment/kubernetes/secrets.yaml
kubectl apply -f deployment/kubernetes/configmap.yaml
kubectl rollout restart deployment/backend -n ai-platform
```

### Recommended Free Hosting

| Platform | Cost | Notes |
|---|---|---|
| **Oracle Cloud OKE** | $0/forever | 4 ARM cores, 24GB RAM — best free option |
| **k3s on Hetzner VPS** | ~€5/month | Lightweight K8s, same manifests work |
| **Docker Desktop K8s** | $0 | Local development only |

---

## 🔄 CI/CD — GitHub Actions

| Workflow | Trigger | Purpose |
|---|---|---|
| `ci.yml` | PR / push | Lint, test, type check |
| `docker.yml` | Push to main | Build + push Docker images |
| `deploy.yml` | After build | Deploy to target environment |
| `backend.yml` | Backend changes | Backend-specific CI |
| `frontend.yml` | Frontend changes | Next.js build + test |
| `security.yml` | Schedule / PR | Security scanning |
| `release.yml` | Tag push | Versioned releases |

---

## 📖 API Reference & Usage Examples

### 🔌 Key Endpoints

| Category | Method | Endpoint | Description |
|---|---|---|---|
| **Health** | `GET` | `/api/v1/health` | Check service health & dependency readiness |
| **Projects** | `GET` | `/api/v1/projects` | List all registered projects |
| **Projects** | `POST` | `/api/v1/projects` | Create a new project workspace |
| **Projects** | `GET` | `/api/v1/projects/{id}/files` | Fetch directory tree structure |
| **Projects** | `GET` | `/api/v1/projects/{id}/files/content` | Read content of a specific file |
| **Projects** | `PUT` | `/api/v1/projects/{id}/files/content` | Save content to a specific file |
| **AI Agent** | `POST` | `/api/v1/projects/{id}/chat/` | Send prompt to LangGraph agent loop |
| **AI Stream** | `GET` | `/api/v1/stream/project/{id}` | SSE stream for real-time AI thoughts & patch generation |
| **Patches** | `POST` | `/api/v1/patches/apply` | Apply AI line-diff patch to codebase |
| **Git** | `GET` | `/api/v1/projects/{id}/git/status` | Get workspace Git status |
| **Git** | `POST` | `/api/v1/projects/{id}/git/commit` | Create Git commit with generated message |
| **Terminal** | `WS` | `/api/v1/terminal/ws/{session_id}` | Interactive WebSocket terminal connection |

---

### 💡 Usage Examples

#### 1. Create a Project (`cURL`)

```bash
curl -X POST "http://localhost:8080/api/v1/projects" \
  -H "Content-Type: application/json" \
  -d '{
    "name": "my-express-app",
    "path": "/workspace/my-express-app",
    "description": "Node.js Express microservice"
  }'
```

#### 2. Chat with AI Agent (`cURL`)

```bash
curl -X POST "http://localhost:8080/api/v1/projects/proj-123/chat/" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Add JWT authentication middleware to app.js",
    "model": "gemini-3.6-flash",
    "active_file": "app.js"
  }'
```

#### 3. Stream AI Agent Output (`JavaScript / EventSource`)

```javascript
const project_id = "proj-123";
const eventSource = new EventSource(`http://localhost:8080/api/v1/stream/project/${project_id}`);

eventSource.onmessage = (event) => {
  const data = JSON.parse(event.data);
  console.log("Agent Step:", data.step, "Output:", data.content);
};

eventSource.onerror = (err) => {
  console.error("SSE stream error:", err);
  eventSource.close();
};
```

#### 4. Python SDK / Client Example

```python
import requests

BASE_URL = "http://localhost:8080/api/v1"

# 1. Check health
health = requests.get(f"{BASE_URL}/health").json()
print("System Health:", health)

# 2. Trigger AI agent request
response = requests.post(
    f"{BASE_URL}/projects/proj-123/chat/",
    json={
        "message": "Refactor database models to use SQLAlchemy 2.0 async syntax",
        "model": "gemini-3.6-flash"
    }
)
print("Agent Response:", response.json())
```

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

