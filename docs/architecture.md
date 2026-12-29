# FinLens AI — Architecture Overview

## Phase 2 Architecture Diagram

```mermaid
flowchart LR
    User["User Browser"] --> FE["Frontend (React + TypeScript + Vite)\nUpload Statements & Transactions Pages"]
    FE -->|"Axios Multipart Upload + TanStack Query\nVITE_API_BASE_URL"| BE["Backend (FastAPI + Pydantic)\nhttp://localhost:8000"]

    subgraph Pipeline["Extraction & Validation Pipeline (backend/app/services/)"]
        Storage["file_storage.py\nValidation, Magic Bytes, UUID Storage"]
        Factory["extraction/parser_factory.py"]
        Parsers["PDF (pdfplumber) | CSV | Excel (openpyxl/xlrd)"]
        Norm["extraction/normalizer.py\nDecimal + Indian/ISO Dates"]
        Val["extraction/validator.py\nWarnings + SHA-256 Duplicates"]
        Storage --> Factory --> Parsers --> Norm --> Val
    end

    BE --> Pipeline
    BE -->|"SQLAlchemy 2.x + Psycopg 3\nNUMERIC(18, 2)"| DB[("PostgreSQL 16\nfinlens_ai")]
    Alembic["Alembic Migrations\n0001 -> 0002"] --> DB
```

## Component Responsibilities

### Frontend (`frontend/`)
- **Upload Statements (`UploadPage.tsx`):** Drag-and-drop & multi-file picker, client-side extension/size validation, real Axios upload progress, processing states, validation warnings, extraction summary, upload history table with delete, and link to extracted transactions.
- **Transactions (`TransactionsPage.tsx`):** Statement selector, extraction-level SQL totals (total debits, credits, duplicates, warnings), `All` / `Debit` / `Credit` filter, and paginated transaction table.
- **Phase 1 Shell Retained:** Dashboard health checks, responsive Sidebar/Header, reusable UI states, and clean placeholders for Analytics, Anomalies, and AI Assistant.

### Backend (`backend/`)
- **`app/api/routes/statements.py`:** Thin FastAPI router exposing:
  - `POST /api/v1/statements/upload`
  - `GET /api/v1/statements`
  - `GET /api/v1/statements/{statement_id}`
  - `GET /api/v1/statements/{statement_id}/transactions`
  - `GET /api/v1/statements/{statement_id}/summary`
  - `DELETE /api/v1/statements/{statement_id}`
- **`app/services/file_storage.py`:** Sanitizes filenames (path traversal protection), checks extensions/MIME/size/emptiness, verifies magic bytes (`%PDF-`, OLE2 XLS, ZIP/OOXML XLSX, text-only CSV), stores under `UPLOAD_DIR` with UUID filenames.
- **`app/services/extraction/`:** FastAPI-independent modular package (`base_parser.py`, `header_utils.py`, `csv_parser.py`, `excel_parser.py`, `pdf_parser.py`, `parser_factory.py`, `normalizer.py`, `validator.py`).
- **`app/services/statement_service.py`:** Orchestrates upload → validation → storage → extraction → normalization → duplicate flagging → PostgreSQL persistence with rollback safety on extraction failures.

### Database (`PostgreSQL 16` + `Alembic`)
- `system_metadata` (`0001_initial_system_metadata`)
- `statements` (`0002_statements_and_transactions`) — document metadata, SHA-256 hash, extraction status, warnings JSON, error details.
- `transactions` (`0002_statements_and_transactions`) — FK to `statements` with `ON DELETE CASCADE`, `NUMERIC(18, 2)` debit/credit/amount/balance, explicit `debit`/`credit` check constraint, deterministic SHA-256 fingerprint, `is_duplicate` flag.

## Implemented vs Planned

| Layer | Implemented (Phases 1–2) | Planned (Future Phases) |
| --- | --- | --- |
| Upload & Extraction | PDF/CSV/XLSX/XLS upload, magic-byte validation, multi-page PDF tables, encoding/delimiter CSV detection, multi-sheet Excel, scanned-PDF detection, normalization, duplicate flagging | OCR for scanned PDFs, bank-specific custom parsers |
| Database | PostgreSQL 16, `statements` & `transactions` with `NUMERIC(18,2)` and Alembic migrations `0001`–`0002` | Categories, budgets, user auth tables |
| Frontend | Health dashboard, multi-file Upload Statements UI, paginated Transactions viewer | Recharts analytics, anomalies review, Gemini AI chat |
| AI / ML | — | Categorization, Scikit-learn anomaly detection, optional Gemini Q&A |
| CI / Infra | Docker Compose (PostgreSQL + Backend) | GitHub Actions CI |
