# FinLens AI — Architecture Overview

## Phase 3 Architecture Diagram

```mermaid
flowchart LR
    User["User Browser"] --> FE["Frontend (React + TypeScript + Vite + Recharts)\nDashboard | Upload | Transactions | Analytics"]
    FE -->|"Axios + TanStack Query\nVITE_API_BASE_URL"| BE["Backend (FastAPI + Pydantic)\nhttp://localhost:8000"]

    subgraph Services["Backend Services (backend/app/services/)"]
        Storage["file_storage.py\nValidation & UUID Storage"]
        Extract["extraction/\nPDF | CSV | Excel | Normalizer | Validator"]
        Cat["categorization/\nRule Registry & Categorizer"]
        Analytics["analytics/\nSQL Aggregation & Insights"]
        Storage --> Extract --> Cat --> Analytics
    end

    BE --> Services
    BE -->|"SQLAlchemy 2.x + Psycopg 3\nNUMERIC(18, 2)"| DB[("PostgreSQL 16\nfinlens_ai")]
    Alembic["Alembic Migrations\n0001 -> 0002 -> 0003"] --> DB
```

## Component Responsibilities

### Frontend (`frontend/`)
- **Dashboard (`DashboardPage.tsx`):** System health cards (API + PostgreSQL), 4 KPI summary cards (Total Income, Total Expenses, Net Cash Flow, Transaction Count), date range filter, refresh button, and 4 responsive Recharts visualizations (Monthly Income vs Expenses, Category Expense Donut, Monthly Cash Flow Line, Income Category Bar).
- **Upload Statements (`UploadPage.tsx`):** Drag-and-drop & multi-file picker, client-side validation, Axios upload progress, warnings, history table with delete, and direct link to extracted transactions.
- **Transactions (`TransactionsPage.tsx`):** Server-side search, statement/category/type/date range filters, sorting by date or amount, category badges (with method/confirmed indicator), inline manual category editing + confirmation + reset to auto, batch recategorize, pagination, and transaction details modal.
- **Analytics (`AnalyticsPage.tsx`):** Statement & date filters, key metrics (average transaction value, largest debit/credit, excluded transfers), deterministic spending insights, all 4 charts, and expense/income category breakdown tables.
- **Future Placeholders:** Anomalies and AI Assistant remain clean Phase 1 placeholders.

### Backend (`backend/`)
- **`app/api/routes/statements.py`:** Upload, list, detail, per-statement transactions, summary, and delete.
- **`app/api/routes/categories.py`:** Category metadata, category summary, cross-statement filtered transaction search, batch rule categorization, manual category override (`PATCH`), and reset to automatic (`POST /recategorize`).
- **`app/api/routes/analytics.py`:** SQL-aggregated `/overview`, `/monthly`, `/categories`, `/income`, and `/insights` endpoints with date-range validation and mixed-currency protection.
- **`app/services/extraction/ocr_service.py`:** Local OCR service (PyMuPDF page rendering at configurable DPI + Tesseract primary / RapidOCR local ONNX fallback) with coordinate-based row reconstruction, multi-line description merging, opening/closing balance separation, low-confidence warnings, and balance reconciliation checks. No external OCR APIs are used.
- **`app/services/categorization/`:** FastAPI-independent deterministic rule engine with 15 registered categories, word-boundary keyword matching, direction checks, confidence scores, and manual override preservation.
- **`app/services/analytics/`:** Decimal-precision SQL aggregation excluding internal transfers from income/expense totals by default.

### Database (`PostgreSQL 16` + `Alembic`)
- `system_metadata` (`0001_initial_system_metadata`)
- `statements` & `transactions` (`0002_statements_and_transactions`) — `NUMERIC(18,2)` monetary columns, explicit `debit`/`credit` constraints, SHA-256 duplicate fingerprinting.
- Categorization metadata (`0003_transaction_categorization`) — `categorization_method` (`rule|manual|ai|uncategorized`), `categorization_confidence` (`NUMERIC(4,3)` in `[0,1]`), `is_category_confirmed` (`BOOLEAN`), and composite analytics indexes.
- Statement OCR metadata (`0004_statement_ocr_metadata`) — nullable `extraction_mode`, `opening_balance` (`NUMERIC(18,2)`), and `closing_balance` (`NUMERIC(18,2)`).

## Implemented vs Planned

| Layer | Implemented (Phases 1–3) | Planned (Future Phases) |
| --- | --- | --- |
| Foundation | FastAPI, React + TS + Vite, Docker Compose, PostgreSQL 16, Alembic `0001`–`0003` | GitHub Actions CI |
| Upload & Extraction | PDF/CSV/XLSX/XLS upload, magic-byte validation, normalization, duplicate flagging | OCR for scanned PDFs, bank-specific parsers |
| Categorization | 15 categories, deterministic rule engine, manual overrides, confirmation & reset | AI-assisted categorization |
| Analytics & UI | SQL-backed overview/monthly/categories/income/insights, Recharts dashboard, searchable Transactions page | Anomaly detection (Scikit-learn), optional Gemini Q&A |
