# FinLens AI

**An AI-powered financial document intelligence platform** — Phases 1–3 deliver a full-stack foundation, multi-format bank statement upload/extraction engine, deterministic transaction categorization, SQL-backed financial analytics, and interactive Recharts dashboards.

---

## Project Overview

FinLens AI ingests bank statements (PDF, CSV, XLSX, XLS), extracts and normalizes transactions with fixed-precision `Decimal` / PostgreSQL `NUMERIC(18, 2)` arithmetic, automatically categorizes transactions with a deterministic rule engine (supporting manual overrides and confirmation), and surfaces income, expenses, cash flow, category breakdowns, and spending insights via SQL aggregations.

Anomaly detection, AI-assisted categorization, and the optional Gemini Q&A assistant are planned for future phases.

---

## Architecture Overview

See [docs/architecture.md](docs/architecture.md) for the full Mermaid architecture diagram.

- **Frontend (`frontend/`):** React 19, TypeScript (strict mode), Vite, Tailwind CSS, React Router, Axios, TanStack Query, Lucide React, Recharts, Vitest.
- **Backend (`backend/`):** Python 3.11+, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2.x, Alembic, Psycopg 3, `pdfplumber`, `pymupdf`, `pytesseract` (optional local Tesseract), `rapidocr-onnxruntime` (local ONNX OCR), `openpyxl`, `xlrd`, `python-multipart`, Pytest, HTTPX.
- **Database (`docker-compose.yml`):** PostgreSQL 16 (`finlens_ai`) with persistent named volume and localhost-only port binding (`127.0.0.1:${POSTGRES_PORT:-5432}:5432`).

---

## API Endpoints

### Health
- `GET /` — API metadata
- `GET /api/v1/health` — application health
- `GET /api/v1/health/db` — live PostgreSQL health

### Statements & Extraction (Phase 2)
- `POST /api/v1/statements/upload` — single or multi-file upload (PDF, CSV, XLSX, XLS)
- `GET /api/v1/statements` — paginated statement history
- `GET /api/v1/statements/{statement_id}` — statement detail & validation warnings
- `GET /api/v1/statements/{statement_id}/transactions` — paginated statement transactions
- `GET /api/v1/statements/{statement_id}/summary` — extraction-level counts & SQL debit/credit totals
- `DELETE /api/v1/statements/{statement_id}` — delete statement, cascaded transactions & stored file

### Categorization & Filtered Transactions (Phase 3)
- `GET /api/v1/categories` — list 15 registered categories with metadata
- `GET /api/v1/categories/summary` — SQL-aggregated category counts & totals
- `GET /api/v1/transactions` — search, filter (`statement_id`, `category`, `transaction_type`, `start_date`, `end_date`), sort (`date|amount`), paginate
- `POST /api/v1/transactions/categorize` — batch rule-based categorization (preserves manual overrides)
- `PATCH /api/v1/transactions/{transaction_id}/category` — manual category override & confirmation
- `POST /api/v1/transactions/{transaction_id}/recategorize` — reset to automatic rule categorization

### Financial Analytics (Phase 3)
- `GET /api/v1/analytics/overview` — total income, expenses, net cash flow, average, largest debit/credit, excluded transfers
- `GET /api/v1/analytics/monthly` — monthly income, expenses, net cash flow, counts
- `GET /api/v1/analytics/categories` — expense breakdown by category (excludes income & transfers)
- `GET /api/v1/analytics/income` — income breakdown by category and month
- `GET /api/v1/analytics/insights` — deterministic spending insights (requires >= 2 months for MoM change)

---

## Local Setup (Windows PowerShell)

### 1. Environment Setup
```powershell
Copy-Item .env.example .env
```
Update `.env` with your local PostgreSQL credentials and a strong `SECRET_KEY`. Never commit `.env` or real bank statements.

### 2. Start PostgreSQL
```powershell
docker compose up -d db
```

### 3. Backend Setup

Use Python 3.11 or 3.12. Python 3.13 is not supported: `rapidocr-onnxruntime` has no release for it.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
python -m uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://localhost:8000/docs`

### 4. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```

App URL: `http://localhost:5173`

---

## Testing & Verification Commands

### Backend (from `backend/`)
```powershell
python -m pip check
pytest -m "not integration"   # Unit tests (synthetic fixtures, no live DB required)
pytest -m integration         # Live PostgreSQL integration tests (no mocks)
```

### Frontend (from `frontend/`)
```powershell
npm run typecheck
npm run build
npm test
```

---

## Current Implementation Status

| Feature | Status |
| --- | --- |
| Phase 1: Full-stack foundation, health checks, Docker Compose, Alembic | Implemented |
| Phase 2: Statement upload (PDF/CSV/XLSX/XLS), extraction, normalization, duplicate detection | Implemented |
| Phase 3: Rule-based categorization (15 categories), manual override & reset APIs | Implemented |
| Phase 3: SQL-backed analytics APIs & deterministic insights (transfer-excluded, currency-safe) | Implemented |
| Phase 3: Recharts Dashboard, Analytics page & enhanced Transactions viewer | Implemented |
| Phase 3.1: Local OCR for scanned & mixed PDFs (PyMuPDF + Tesseract/RapidOCR) | Implemented |
| Anomaly detection (Scikit-learn) | Planned |
| Optional Gemini AI assistant & AI categorization | Planned |
| GitHub Actions CI | Planned |
