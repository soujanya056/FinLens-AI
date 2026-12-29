# FinLens AI

**An AI-powered financial document intelligence platform** — Phase 1 full-stack foundation (React + TypeScript, FastAPI, PostgreSQL, SQLAlchemy 2.x, Alembic, and Docker Compose).

---

## Project Description

FinLens AI is designed to extract transactions from bank statements (PDF, CSV, Excel, and supported images), normalize and categorize records, accurately separate `CREDIT` and `DEBIT` transactions using `Decimal` precision, detect unusual spending patterns (anomaly detection), present interactive dashboards, and offer an optional Gemini AI assistant grounded in deterministically computed financial data.

---

## Architecture Overview

See [docs/architecture.md](docs/architecture.md) for the full Mermaid diagram and component breakdown.

- **Frontend (`frontend/`):** React 19, TypeScript (strict mode), Vite, Tailwind CSS, React Router, Axios, TanStack Query, Lucide React.
- **Backend (`backend/`):** Python 3.11+, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2.x, Alembic, Psycopg 3, Pytest, HTTPX.
- **Database (`docker-compose.yml`):** PostgreSQL 16 (`finlens_ai`) with persistent named volume and localhost-only port binding (`127.0.0.1:5432`) for local development.
- **Core Principles:** Deterministic financial calculations outside any LLM, `Numeric`/`Decimal` amounts, explicit `CREDIT`/`DEBIT` separation, honest anomaly detection terminology (not fraud detection), and no SQLite fallback for PostgreSQL.

---

## Technology Stack

| Layer | Implemented (Phase 1) | Planned (Future Phases) |
| --- | --- | --- |
| Frontend | React, TypeScript, Vite, Tailwind CSS, React Router, Axios, TanStack Query, Lucide React, Vitest | Recharts dashboards, statement upload UI, transaction tables, AI chat |
| Backend | FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2.x, Alembic, Psycopg 3, Pytest, HTTPX | Statement parsing (PDF/CSV/Excel/images), categorization, analytics APIs |
| Database | PostgreSQL 16, `system_metadata` starter table, Alembic revision `0001_initial_system_metadata` | Normalized financial schema with `Numeric` amounts and `CREDIT`/`DEBIT` types |
| AI / ML | — | Pandas, NumPy, Scikit-learn (anomaly detection), optional Gemini API |
| Infra / CI | Docker Compose (PostgreSQL + Backend), Dockerfile | GitHub Actions CI |

---

## Repository Structure

```text
FinLens-AI/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/      # Reusable Header, Sidebar, StatusBadge, Loading/Error/Empty states
│   │   ├── hooks/           # TanStack Query health hooks
│   │   ├── layouts/         # Responsive AppLayout shell
│   │   ├── pages/           # 7 pages (Dashboard + 6 clean placeholders / settings)
│   │   ├── services/        # Centralized Axios API client & health service
│   │   ├── test/            # Vitest setup and component tests
│   │   ├── types/           # TypeScript interfaces
│   │   ├── utils/           # Lightweight helpers
│   │   ├── App.tsx
│   │   ├── index.css
│   │   └── main.tsx
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   └── vite.config.ts
├── backend/
│   ├── alembic/             # Migration environment & initial revision
│   ├── app/
│   │   ├── api/routes/      # Health endpoints (/api/v1/health, /api/v1/health/db)
│   │   ├── core/            # Pydantic Settings configuration
│   │   ├── db/              # SQLAlchemy Base, engine, session & dependency
│   │   ├── models/          # Minimal SystemMetadata model
│   │   ├── schemas/         # Pydantic response models
│   │   ├── services/        # Database health check service
│   │   ├── utils/
│   │   └── main.py          # FastAPI app factory & CORS
│   ├── tests/               # Unit tests & live PostgreSQL integration test
│   ├── alembic.ini
│   ├── Dockerfile
│   ├── pytest.ini
│   └── requirements.txt
├── database/                # Reserved for future DB scripts/notes
├── docs/
│   └── architecture.md      # Phase 1 Mermaid architecture diagram
├── tests/                   # Reserved for future cross-stack/synthetic fixtures
├── docker-compose.yml
├── .env.example
├── .gitignore
└── README.md
```

---

## Prerequisites

- **Git**
- **Docker Desktop** (for PostgreSQL 16 and optional containerized backend)
- **Python 3.11+** (for running FastAPI locally outside Docker)
- **Node.js 20+** and **npm** (for running Vite / React locally)

---

## Local Setup (Windows PowerShell)

### 1. Environment Setup

Copy the template and replace placeholder values with your own local credentials:

```powershell
Copy-Item .env.example .env
```

Required variables in `.env`:
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- `DATABASE_URL` (matching `postgresql+psycopg://USER:PASSWORD@localhost:5432/finlens_ai`)
- `SECRET_KEY`
- `VITE_API_BASE_URL=http://localhost:8000` (read automatically by Vite from the repo root)

Never commit `.env` or real credentials.

### 2. Start PostgreSQL

```powershell
docker compose up -d db
```

To verify health:

```powershell
docker compose ps
```

*(Optional)* To run both PostgreSQL and the backend in Docker (automatically runs `alembic upgrade head` on startup):

```powershell
docker compose up -d --build
```

### 3. Backend Setup (Local Python)

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

Endpoints:
- Root: `http://localhost:8000/`
- API health: `http://localhost:8000/api/v1/health`
- Database health: `http://localhost:8000/api/v1/health/db`
- Interactive docs: `http://localhost:8000/docs`

### 4. Frontend Setup

In a separate terminal:

```powershell
cd frontend
npm install
npm run dev
```

App URL: `http://localhost:5173`

---

## Testing & Verification Commands

### Backend (from `backend/`)

Unit tests (API routes, configuration validation, mocked DB failure handling):

```powershell
pytest -m "not integration"
```

Live PostgreSQL integration test (requires running PostgreSQL):

```powershell
pytest -m integration
```

### Frontend (from `frontend/`)

TypeScript strict type check:

```powershell
npm run typecheck
```

Unit/component tests (Vitest + Testing Library):

```powershell
npm test
```

Production build check (runs `tsc --noEmit && vite build`):

```powershell
npm run build
```

---

## Current Implementation Status

| Feature | Status |
| --- | --- |
| Repository structure, `.gitignore`, `.env.example`, `README.md` | Implemented |
| Architecture diagram (`docs/architecture.md`) | Implemented |
| React + TypeScript + Vite + Tailwind app shell & 7 routes | Implemented |
| Centralized Axios client & TanStack Query health integration | Implemented |
| FastAPI app factory, CORS, Pydantic Settings | Implemented |
| `GET /`, `GET /api/v1/health`, `GET /api/v1/health/db` | Implemented |
| SQLAlchemy 2.x PostgreSQL engine & Alembic initial migration | Implemented |
| Docker Compose (`db` + `backend`) | Implemented |
| Backend unit tests & live DB integration test scaffold | Implemented |
| Frontend Vitest component tests | Implemented |
| Bank statement extraction (PDF/CSV/Excel/images) | Planned |
| Normalized financial schema (`Numeric`, `CREDIT`/`DEBIT`) | Planned |
| Analytics dashboards & Recharts visualizations | Planned |
| Anomaly detection pipeline (Scikit-learn) | Planned |
| Optional Gemini AI assistant | Planned |
| GitHub Actions CI | Planned |
