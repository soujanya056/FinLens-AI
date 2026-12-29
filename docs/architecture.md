# FinLens AI — Architecture Overview

## Phase 1 Foundation Diagram

```mermaid
flowchart LR
    User["User Browser"] --> FE["Frontend (React + TypeScript + Vite)\nhttp://localhost:5173"]
    FE -->|"Axios + TanStack Query\nVITE_API_BASE_URL"| BE["Backend (FastAPI + Pydantic)\nhttp://localhost:8000"]
    BE -->|"SQLAlchemy 2.x + Psycopg 3"| DB[("PostgreSQL 16\nfinlens_ai (Docker)\n127.0.0.1:5432")]
    Alembic["Alembic Migrations"] -->|"alembic upgrade head"| DB
```

## Component Responsibilities

### Frontend (`frontend/`)
- **Layout & Navigation:** Persistent responsive sidebar (`AppLayout`, `Sidebar`, `Header`) with routes for Dashboard, Upload Statements, Transactions, Analytics, Anomalies, AI Assistant, and Settings.
- **API Connectivity:** Centralized Axios instance (`src/services/api.ts`) configured via `VITE_API_BASE_URL`, consumed by TanStack Query hooks (`src/hooks/useHealth.ts`).
- **UI States:** Reusable `StatusBadge`, `LoadingState`, `ErrorState`, `EmptyState`, and `PlaceholderPage` components.

### Backend (`backend/`)
- **`app/core/config.py`:** Environment-validated Pydantic Settings (rejects non-PostgreSQL URLs, normalizes `postgresql://` to `postgresql+psycopg://`).
- **`app/db/`:** SQLAlchemy 2.x declarative base, engine caching, session factory, and `get_db` request dependency.
- **`app/models/`:** Minimal `SystemMetadata` model for Phase 1 migration/persistence verification. Full financial schema is deferred to a later phase.
- **`app/schemas/` & `app/services/`:** Typed Pydantic responses and infrastructure health check helper that executes `SELECT 1` without exposing credentials or stack traces.
- **`app/api/routes/health.py`:** Exposes `GET /api/v1/health` and `GET /api/v1/health/db`.
- **`alembic/`:** Configured against `app.db.base.Base.metadata` and `Settings.sqlalchemy_database_url` with initial revision `0001_initial_system_metadata`.

### Database (`docker-compose.yml`)
- **PostgreSQL 16 (`postgres:16-alpine`)** with persistent named volume `finlens_postgres_data`, health check via `pg_isready`, and localhost-only port binding (`127.0.0.1:5432:5432`) for local development.
- Environment-based credentials only; no secrets committed to the repository.

## Implemented vs Planned

| Layer | Implemented (Phase 1) | Planned (Future Phases) |
| --- | --- | --- |
| Frontend | App shell, routing, 7 pages, live health status integration, strict TypeScript build | File upload UI, transaction tables, Recharts dashboards, AI assistant chat |
| Backend | FastAPI app factory, CORS, Pydantic Settings, `/`, `/api/v1/health`, `/api/v1/health/db` | Document parsing (PDF/CSV/Excel/images), normalization, Decimal ledger, anomaly detection, Gemini Q&A |
| Database | PostgreSQL Docker service, SQLAlchemy 2.x engine/session, Alembic initial migration | Normalized financial schema with `Numeric` amounts and explicit `CREDIT`/`DEBIT` types |
| Testing | Unit tests (API, config, DB failure handling), live PostgreSQL integration test, frontend render/health tests | Parser accuracy tests with synthetic fixtures, ML evaluation suite, GitHub Actions CI |
