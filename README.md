# FinLens AI

**An AI-powered financial document intelligence platform** — currently in fresh repository initialization for a clean, modular rebuild.

---

## Project Overview

FinLens AI is designed to ingest bank statements in multiple formats, extract and normalize financial transactions, accurately separate credits and debits, analyze spending patterns, detect unusual transactions, and present insights through interactive dashboards and an optional AI assistant backed by PostgreSQL.

This repository is a clean rebuild focused on engineering rigor, financial data accuracy, testability, and security.

---

## Problem Statement

Personal and small-business bank statements arrive in inconsistent layouts across PDFs, spreadsheets, CSV exports, and scanned images. Manually cleaning, categorizing, reconciling credits versus debits, and spotting unusual spending is slow and error-prone. Naive AI-only wrappers compound the problem by letting LLMs perform arithmetic, leading to unreliable financial totals.

FinLens AI addresses this by pairing deterministic data extraction, normalization, and decimal-precision accounting logic with targeted ML-based anomaly detection and optional LLM-assisted Q&A.

---

## Key Objectives

- Parse bank statements accurately across PDF, CSV, Excel, and supported image formats.
- Normalize descriptions and categorize transactions consistently.
- Enforce explicit `CREDIT` and `DEBIT` separation using `Numeric`/`Decimal` amounts.
- Keep all deterministic financial calculations outside the LLM.
- Surface unusual transactions and spending patterns accurately as **anomaly detection** (not fraud detection).
- Store financial data securely in a normalized PostgreSQL schema.
- Build incrementally with automated tests and CI checks at every major milestone.

---

## Planned Features

> **Status:** All features below are currently **planned** and not yet implemented.

- **Document Ingestion & Extraction (Planned):** Upload and extract structured transaction rows from PDF, CSV, Excel, and supported image bank statements.
- **Normalization & Categorization (Planned):** Clean merchant/narration text, deduplicate entries, and categorize transactions.
- **Accurate Credit/Debit Accounting (Planned):** Explicitly classify each transaction as `CREDIT` or `DEBIT` using fixed-precision `Decimal` arithmetic (`Numeric` in PostgreSQL).
- **Anomaly Detection & Spending Analytics (Planned):** Identify unusual transaction amounts and spending deviations using statistical and Scikit-learn methods (described strictly as anomaly detection, not fraud detection).
- **Interactive Dashboards (Planned):** Visualize cash flow, category breakdowns, monthly trends, and flagged anomalies.
- **AI Financial Assistant (Planned):** Optional Gemini-powered assistant for natural-language questions grounded in structured, deterministically computed financial data.
- **Secure Storage & Migrations (Planned):** Normalized PostgreSQL database managed with SQLAlchemy and Alembic migrations.

---

## Technology Stack

### Frontend *(Planned)*
- React
- TypeScript
- Vite
- Tailwind CSS
- Recharts
- React Router
- TanStack Query

### Backend *(Planned)*
- Python
- FastAPI
- Pydantic
- SQLAlchemy
- Alembic

### Database *(Planned)*
- PostgreSQL
- Normalized relational schema
- `Numeric` / `Decimal` financial amounts
- Explicit `CREDIT` and `DEBIT` transaction types

### AI / ML *(Planned)*
- Pandas
- NumPy
- Scikit-learn
- Gemini API (optional AI assistance)

### Infrastructure & Quality *(Planned)*
- Docker & Docker Compose
- Pytest
- GitHub Actions

---

## Repository Structure

```text
FinLens-AI/
├── frontend/        # React + TypeScript + Vite web application (planned)
├── backend/         # FastAPI backend, parsing, analytics & AI services (planned)
├── database/        # PostgreSQL schema, migrations & seeds (planned)
├── tests/           # Automated tests and safe synthetic fixtures (planned)
├── docs/            # Architecture diagrams and technical documentation (planned)
├── .env.example     # Environment variable template (no real secrets)
├── .gitignore       # Excludes secrets, uploads, caches, builds, and local DBs
└── README.md        # Project overview and setup documentation
```

---

## Local Setup Instructions

> **Note:** Application code, dependency manifests, and Docker configuration have not been added yet. Steps marked *(Planned)* will become runnable as each layer is implemented.

### Prerequisites
- Git
- Python 3.11+ *(Planned — backend setup pending)*
- Node.js 20+ *(Planned — frontend setup pending)*
- PostgreSQL 15+ or Docker Desktop *(Planned — database setup pending)*

### 1. Clone the repository *(Available once pushed to GitHub)*
```powershell
git clone <YOUR_GITHUB_REPOSITORY_URL>
cd FinLens-AI
```

### 2. Configure environment variables *(Available now)*
```powershell
Copy-Item .env.example .env
```
Update `.env` with your local PostgreSQL credentials, a strong random `SECRET_KEY`, and (optionally) a `GEMINI_API_KEY`. Never commit `.env` to Git.

### 3. Backend setup *(Planned)*
Not yet implemented. FastAPI dependencies, virtual environment setup, and Alembic migrations will be documented here once `backend/` is initialized.

### 4. Frontend setup *(Planned)*
Not yet implemented. Vite + React installation and dev server commands will be documented here once `frontend/` is initialized.

### 5. Database & Docker setup *(Planned)*
Not yet implemented. PostgreSQL schema initialization and `docker compose` instructions will be documented here once `database/` and container configs are added.

### 6. Running tests *(Planned)*
Not yet implemented. Pytest commands and synthetic fixture guidelines will be added as tests are built under `tests/`.

---

## Engineering & Security Principles

- **No LLM arithmetic:** Deterministic financial calculations are always computed in Python/SQL using `Decimal` / `Numeric`.
- **Explicit transaction polarity:** Credits and debits are modeled explicitly (`CREDIT` / `DEBIT`), never inferred ambiguously.
- **Honest ML terminology:** Unusual spending flags are described as **anomaly detection**, never as guaranteed fraud detection.
- **Simple architecture:** Modular monolith first — no unnecessary microservices.
- **Data privacy:** Real bank statements, personal financial records, uploaded files, and secrets must never be committed to this repository. Only synthetic data may be placed in `tests/fixtures/`.

---

## Development Status

| Phase | Status |
| --- | --- |
| Repository initialization, `.gitignore`, `.env.example`, `README.md` | In progress |
| GitHub repository setup & initial commit | Pending review |
| Database schema & migrations (`database/`) | Planned |
| FastAPI backend & document ingestion (`backend/`) | Planned |
| Analytics & anomaly detection pipeline | Planned |
| React + TypeScript dashboard (`frontend/`) | Planned |
| Optional Gemini AI assistant | Planned |
| Docker & GitHub Actions CI | Planned |
