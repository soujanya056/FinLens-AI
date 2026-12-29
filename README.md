# FinLens AI

**An AI-powered financial document intelligence platform** — Phase 2 adds a complete financial statement upload, extraction, normalization, validation, and PostgreSQL persistence pipeline for PDF, CSV, XLSX, and XLS bank statements.

---

## Project Overview

FinLens AI ingests bank statements across multiple formats, extracts and normalizes transactions with fixed-precision `Decimal` / PostgreSQL `NUMERIC(18, 2)` arithmetic, separates `debit` and `credit` explicitly, flags potential duplicates without silently deleting legitimate repeated rows, and exposes paginated REST APIs connected to a React + TypeScript interface.

Analytics, ML anomaly detection, and the optional Gemini AI assistant are deferred to later phases.

---

## Architecture Overview

See [docs/architecture.md](docs/architecture.md) for the full Mermaid architecture diagram.

- **Frontend (`frontend/`):** React 19, TypeScript (strict mode), Vite, Tailwind CSS, React Router, Axios, TanStack Query, Lucide React, Vitest.
- **Backend (`backend/`):** Python 3.11+, FastAPI, Uvicorn, Pydantic Settings, SQLAlchemy 2.x, Alembic, Psycopg 3, `pdfplumber`, `openpyxl`, `xlrd`, `python-multipart`, Pytest, HTTPX.
- **Database (`docker-compose.yml`):** PostgreSQL 16 (`finlens_ai`) with persistent named volume and localhost-only port binding (`127.0.0.1:${POSTGRES_PORT:-5432}:5432`).

---

## API Endpoints

### Health
- `GET /` — API metadata
- `GET /api/v1/health` — application health
- `GET /api/v1/health/db` — live PostgreSQL health

### Statements & Transactions (Phase 2)
- `POST /api/v1/statements/upload` — single or multi-file upload (PDF, CSV, XLSX, XLS)
- `GET /api/v1/statements` — paginated statement history
- `GET /api/v1/statements/{statement_id}` — statement detail & validation warnings
- `GET /api/v1/statements/{statement_id}/transactions` — paginated transactions (`?page=1&page_size=25&transaction_type=debit|credit`)
- `GET /api/v1/statements/{statement_id}/summary` — extraction-level counts and deterministic SQL debit/credit totals
- `DELETE /api/v1/statements/{statement_id}` — delete statement, cascaded transactions, and stored file

---

## Extraction Capabilities

| Format | Capabilities |
| --- | --- |
| **PDF** (`pdfplumber`) | Multi-page table extraction (with header continuation across pages), text-line fallback with warning, scanned/image-only PDF detection (clear OCR-required error). |
| **CSV** | UTF-8 / UTF-8-SIG / CP1252 / Latin-1 decoding, delimiter detection (`,`, `;`, `\t`, `|`), banner-row skipping, flexible header aliases, binary rejection. |
| **Excel** (`openpyxl` / `xlrd`) | Multi-sheet detection picking the best transaction worksheet, date preservation, `Decimal` precision from float representations via `repr()`, corrupted workbook handling. |

All formats pass through shared normalization (`DD-MM-YYYY`, `DD/MM/YYYY`, `YYYY-MM-DD`, `DD-MMM-YYYY`, Indian currency symbols/markers, separate Debit/Credit and signed Amount columns, explicit rejection of ambiguous unsigned amounts) and deterministic SHA-256 duplicate flagging.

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
| Phase 2: Statement upload (PDF/CSV/XLSX/XLS), validation, magic-byte checks | Implemented |
| Phase 2: Modular extraction, normalization, warnings, duplicate detection | Implemented |
| Phase 2: `statements` & `transactions` schema (`NUMERIC(18,2)`) & API | Implemented |
| Phase 2: Upload Statements & Transactions frontend pages | Implemented |
| OCR for scanned/image-only PDFs | Planned |
| Analytics & Recharts dashboards | Planned |
| Anomaly detection (Scikit-learn) | Planned |
| Optional Gemini AI assistant | Planned |
| GitHub Actions CI | Planned |
