# NPL Digital — Nepal Premier League Web Platform

A full-stack, database-driven cricket league platform built for the **Nepal Premier League (NPL)** using **React + Tailwind CSS + Chart.js**, **Python FastAPI + WebSockets**, and **PostgreSQL 16**.

## Implemented Modules

- **Public Portal:** Dynamic Homepage, Teams & Squads, Players Directory & DB-calculated Profiles, Match Centre (`Live`, `Upcoming`, `Completed`), Full SQL-backed Scorecards, Ball-by-Ball Commentary, Automated Points Table & Official ICC Net Run Rate, Statistics & Analytics Hub (Orange/Purple Cap, Team Records, Head-to-Head), and Chart.js Match Progression (Worm Graph, Manhattan Runs-per-Over, Run Breakdown).
- **Ball-by-Ball T20 Scoring Engine:** Pure-Python MCC T20 rules engine, PostgreSQL row-locked atomic transactions (`SELECT ... FOR UPDATE`), `Idempotency-Key` deduplication, controlled delivery correction & soft-voiding with immutable `delivery_audit_logs`, DLS target revisions, Super Over support (2-wicket all-out rule), and real-time FastAPI WebSocket live score broadcasts (`/ws/matches/{match_id}`).
- **Admin & Scorer Consoles:** Argon2id + JWT authentication with role-based access control (`admin` vs match-assigned `scorer`).
- **Historical NPL ETL Pipeline:** Idempotent Cricsheet importer loading 3 verified NPL seasons (2024, 2025, 2026 — 94 matches, 247 players, 21,827 deliveries, 1,294 wickets) with automated reconciliation reporting.

## Quick Start

### 1. Start PostgreSQL 16
```powershell
docker compose up -d postgres --wait
# Optional pgAdmin at http://localhost:5050
docker compose --profile tools up -d
```

### 2. Backend Setup, Migration, Seed & Historical NPL ETL
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\python.exe -m app.database.seed

# Import verified historical NPL seasons (2024–2026) from repo root:
cd ..
backend\.venv\Scripts\python.exe -m etl.import_cricsheet_npl

# Start FastAPI server (Swagger UI: http://localhost:8000/docs)
cd backend
.\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

### 3. Frontend Setup (React + Vite + Tailwind + Chart.js)
```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

### 4. Automated QA, Lint & Test Suite
```powershell
# Backend + ETL lint
backend\.venv\Scripts\python.exe -m ruff check --config backend\pyproject.toml backend\app backend\tests backend\migrations etl

# All 29 unit, PostgreSQL constraint, scoring engine, NRR, and WebSocket tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend ESLint + production build
cd ..\frontend
npm run lint
npm run build
```
