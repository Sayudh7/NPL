# NPL Digital — Project Blueprint, Architecture & Development Plan

> [!IMPORTANT]
> **Review Checkpoint (Step 10):** This blueprint—together with [02_database_design.md](file:///C:/Users/msdsa/.gemini/antigravity/brain/fb222143-6d50-4d29-a966-6294a0ba3400/02_database_design.md) and [03_api_specification.md](file:///C:/Users/msdsa/.gemini/antigravity/brain/fb222143-6d50-4d29-a966-6294a0ba3400/03_api_specification.md)—is our pre-implementation design proposal. **No application code has been generated yet.** Please review and approve (or request adjustments to) these designs before we initialize the repository and start Week 1–4 foundation work.

---

## STEP 1: Specification Analysis & Environment Audit

### 1.1 Workspace & Local Environment Check
We inspected `c:\Users\msdsa\C programming codes\NPL` and verified your local development toolchain:

| Check | Status / Detected Version | Architectural Implication |
| :--- | :--- | :--- |
| Workspace Directory | Empty directory (clean slate) | Safe to initialize Git, folder structure, and `docker-compose.yml` after approval. |
| Python | `3.13.3` | Modern Python; ensure SQLAlchemy 2.0+, Pydantic v2, FastAPI, and `psycopg` (v3) / `psycopg2-binary` wheels are pinned to Python 3.13-compatible versions. |
| Node.js / npm | `v24.18.0` / `11.16.0` | Ready for Vite + React 18/19 + Tailwind CSS. |
| Git | `2.49.0` | Ready for feature-branch & Pull Request workflow. |
| Docker | `29.6.2` | **Recommended:** Run PostgreSQL 16 (and optionally pgAdmin) via `docker-compose.yml` so all 4 teammates have identical database versions without OS install headaches. |
| Local `psql` CLI | Not found on `PATH` | We can use `docker exec -it npl_postgres psql ...`, DBeaver, or pgAdmin locally. |

### 1.2 Nepal Premier League (NPL) Domain Grounding
To ensure our database and UI reflect the real Nepal Premier League organized by the **Cricket Association of Nepal (CAN)**:
- **Franchise Structure (8 Teams):** Biratnagar Kings, Chitwan Rhinos, Janakpur Bolts, Kathmandu Gurkhas (formerly Kathmandu Gorkhas), Karnali Yaks, Lumbini Lions, Pokhara Avengers, and Sudurpaschim Royals.
- **Tournament Format:** Single round-robin League Stage (28 matches) followed by a 4-team Page Playoff (Qualifier 1, Eliminator, Qualifier 2, Final = 32 matches per season).
- **Historical Coverage:** NPL Season 1 (2024), Season 2 (2025), and Season 3 (2026) — plus future seasons created via the Admin Dashboard.
- **Primary Venue:** Tribhuvan University International Cricket Ground (Kirtipur, Kathmandu), with multi-venue schema support for future expansion.

### 1.3 Core Pedagogical & Engineering Goals
Because this is a **3-month academic Computer Engineering project for 4 students**, the design optimizes for:
1. **DBMS Depth:** True 3NF relational modeling, strict PostgreSQL constraints, explicit SQL CTE/window/aggregation queries alongside SQLAlchemy ORM, and transaction isolation.
2. **Cricket Correctness:** A deterministic Python scoring engine backed by unit tests for MCC T20 Laws.
3. **Parallel Team Velocity:** Clear module boundaries and locked API/DB contracts so all 4 members can work simultaneously without merge-conflict bottlenecks.

---

## STEP 2: Missing Requirements, Technical Risks & Hidden Assumptions

Before writing any code, here are **14 critical gaps and subtle cricket/engineering traps** identified from the specification and how our design resolves them:

### A. Cricket Domain & Scoring Edge Cases
1. **Batter Balls Faced vs. Legal Deliveries (Wide vs. No-Ball):**
   - *Common Mistake:* Assuming `balls_faced` equals `is_legal_delivery`.
   - *Actual MCC Rule:* A **No-Ball** is *not* a legal delivery for the over, **but it DOES count as a ball faced by the batter** (affecting Strike Rate!). A **Wide** counts as neither a legal delivery nor a ball faced.
   - *Solution:* Store both `is_legal_delivery` and `counts_as_ball_faced` explicitly on `deliveries`.
2. **Composite Extras on a Single Ball:**
   - *Scenario:* Bowler bowls a **No-Ball**, batter misses, keeper misses, and batters run **4 Byes** (`1 nb + 4 b = 5 extras`). The bowler concedes only `1` run (not `5`).
   - *Solution:* Separate `delivery_extras` table with `(delivery_id, extra_type)` uniqueness and a `charged_to_bowler` boolean.
3. **Wickets That Don't Count Against Bowler or Team:**
   - *Retired Hurt* does **not** increment team wickets lost and the batter can return later. *Retired Out* **does** increment team wickets lost, but is **not** credited to the bowler. *Stumped* off a **Wide** **is** credited to the bowler! *Run-out* off a legal ball or extra is **never** credited to the bowler.
   - *Solution:* Explicit `counts_as_team_wicket` and `credited_to_bowler` flags on `wickets`, computed and validated by the Python scoring service.
4. **Net Run Rate (NRR) Special Rules:**
   - *All-Out Rule:* If a team is all out for 120 in 16.3 overs (99 balls) in a 20-over match, their NRR denominator is **20.0 overs** (120 balls), *not* 16.5 overs.
   - *Fractional Overs Math:* `16.3` overs means `16 + 3/6 = 16.5` decimal overs — never divide by `16.3`!
   - *League vs. Playoffs:* Points Table & NRR only include `stage = 'league'` matches.
   - *No-Result / Abandoned:* Excluded from NRR totals; each team receives 1 point.
   - *DLS Rain-Reduced Matches:* Team 1's NRR runs/overs are adjusted to `(revised_target - 1)` in `revised_overs` per ICC Playing Conditions.
   - *Super Overs:* Excluded from NRR and standard career/season batting & bowling statistics.
5. **Tied League Matches & Tie-Breakers:**
   - In T20 franchise leagues, tied matches go to a **Super Over** (potentially multiple Super Overs!). The winner gets 2 points, loser gets 0. Points Table tie-breaker order: `Points DESC → Wins DESC → NRR DESC → Head-to-Head`.

### B. Database & Concurrency Risks
6. **Concurrent Scorer Race Conditions:**
   - *Risk:* Scorer double-clicks "Submit Ball" or two tabs submit ball 3.4 simultaneously, creating duplicate deliveries or corrupted strike state.
   - *Solution:* (a) `Idempotency-Key` header on `POST /deliveries`, (b) PostgreSQL row-level lock (`SELECT ... FOR UPDATE` on the `innings` row) inside a single transaction, and (c) partial unique index on `(innings_id, innings_sequence) WHERE is_active = TRUE`.
7. **Scorer Mistake Correction & Auditability:**
   - *Risk:* Simply doing `UPDATE deliveries SET runs = 4` destroys audit history and leaves downstream `fall_of_wickets`, striker/non-striker state, and cached innings totals out of sync.
   - *Solution:* Every correction writes an immutable JSONB before/after record to `delivery_audit_logs` and deterministically recalculates the innings state & derived statistics inside the same DB transaction.
8. **Missing Entities in Initial List:**
   - Added `season_teams` (handles per-season captains, coaches, and franchise renames like *Kathmandu Gorkhas → Kathmandu Gurkhas*).
   - Added `match_scorers` (enforces "Scorer can access assigned matches").
   - Added `officials` (normalized out of `match_officials`).
   - Added `data_sources` & `import_runs` (tracks ETL provenance, repeatability, and verification status).
   - Merged `news` and `announcements` into a single categorized `announcements` table (simpler schema, zero duplication).

### C. ETL, Auth & Real-Time Risks
9. **Player Name Disambiguation Across Datasets:**
   - *Risk:* Cricsheet uses `"DS Airee"`, Kaggle CSVs may use `"Dipendra Singh Airee"` or `"D. S. Airee"`. Naive string matching creates duplicate player records.
   - *Solution:* Use Cricsheet's `people.csv` registry ID (`cricsheet_id`) as canonical external ID + a `player_aliases` lookup table in the ETL pipeline + an unmatched-player validation report before loading.
10. **WebSocket Reconnection & Missed Events:**
    - *Risk:* A mobile viewer loses Wi-Fi for 15 seconds and misses 2 balls, showing a stale score or duplicate commentary lines.
    - *Solution:* Every WebSocket message includes a monotonic `event_seq` (linked to `innings_sequence` + revision). On initial connect *or* reconnect, the server sends a full `scorecard_snapshot` payload so the client always heals to DB truth.
11. **JWT Refresh & Role Revocation:**
    - *Risk:* Long-lived access tokens cannot be revoked if a scorer account is compromised.
    - *Solution:* Short-lived JWT Access Token (30 min) + HTTP-only Refresh Token (or re-login flow) with active-user DB check on admin/scorer write routes.
12. **Media / Asset Storage (Team Logos & Player Photos):**
    - *Risk:* Storing binary blobs in PostgreSQL bloats backups; hotlinking external images causes broken links during viva.
    - *Solution:* Store image paths/URLs in PostgreSQL and serve uploaded/curated static assets from FastAPI (`/static/uploads/...`) with strict MIME/size validation on uploads.
13. **Python 3.13 Compatibility:**
    - *Risk:* Older tutorials pin `pydantic==1.x` or old `psycopg2` that fail to compile on Python 3.13 on Windows.
    - *Solution:* Use `psycopg[binary]>=3.2` (or `psycopg2-binary>=2.9.10`), `SQLAlchemy>=2.0.36`, `FastAPI>=0.115`, `Pydantic>=2.10`, `Alembic>=1.14`.
14. **Scope Creep Warning (3-Month Constraint):**
    - *Risk:* Trying to build complex DLS calculator math UI, AI commentary generation, and multi-language support before finishing core scoring & analytics.
    - *Solution:* Support DLS **manual revised target & revised overs entry** (which is how real match referees communicate DLS targets to scorers!), and keep Module K (News/Announcements) lightweight until after Week 10.

---

## STEP 3: Finalized System Architecture

### 3.1 High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Clients["Client Layer (Browser / Mobile / Tablet)"]
        PublicUI["React Public Portal\n(Home, Teams, Players, Match Centre,\nLive Scorecard, Points Table, Charts)"]
        AdminUI["React Admin & Scorer Console\n(Tournament CRUD, Squads, Match Setup,\nBall-by-Ball Scorer Pad)"]
    end

    subgraph API["FastAPI Backend (Python 3.13)"]
        REST["REST API Routers\n(/api/v1/* + OpenAPI/Swagger)"]
        Auth["JWT Auth & RBAC\n(Admin / Assigned Scorer)"]
        WS["WebSocket Connection Manager\n(/ws/matches/{match_id})"]
        
        subgraph Domain["Service & Domain Layer"]
            ScoringEngine["T20 Ball-by-Ball Scoring Engine\n(Rules, Validation, Strike Rotation,\nOver/Innings State, Corrections)"]
            StatsService["Statistics & Analytics Service\n(Scorecards, Points Table, NRR,\nChart Aggregations)"]
            MatchService["Tournament & Match Service"]
        end

        Repo["Repository & SQL Layer\n(SQLAlchemy 2.0 ORM + Parameterized Raw SQL)"]
    end

    subgraph DataLayer["Data & ETL Layer"]
        PG[("PostgreSQL 16\n(Normalized 3NF Schema +\nViews + Audit Logs)")]
        ETL["Python ETL Pipeline\n(Extract → Normalize → Validate → Load)"]
        Sources[("External Sources\nCricsheet JSON, Kaggle/HF CSVs")]
    end

    PublicUI -- "HTTP/JSON (Axios)" --> REST
    AdminUI -- "HTTP/JSON + Bearer JWT" --> REST
    PublicUI <-- "Live Updates (WebSocket)" --> WS
    AdminUI <-- "Live Sync (WebSocket)" --> WS

    REST --> Auth
    Auth --> MatchService
    Auth --> ScoringEngine
    REST --> StatsService

    ScoringEngine -- "Atomic Tx + Row Lock" --> Repo
    ScoringEngine -- "Publish Committed Snapshot" --> WS
    StatsService --> Repo
    MatchService --> Repo
    Repo --> PG

    Sources --> ETL
    ETL -- "Idempotent Load + Import Report" --> PG
```

### 3.2 Real-Time Scoring & WebSocket Sequence

```mermaid
sequenceDiagram
    actor Scorer
    participant UI as Scorer Console (React)
    participant API as FastAPI Scoring Route
    participant Engine as Scoring Engine (Python)
    participant DB as PostgreSQL (Transaction)
    participant WS as WebSocket Manager
    participant Viewers as Live Viewers (React)

    Scorer->>UI: Records ball (e.g., 4 runs / Wicket / Wide)
    UI->>API: POST /api/v1/scorer/matches/{id}/deliveries<br/>(JWT + Idempotency-Key)
    API->>Engine: Validate RBAC + Match/Innings state
    Engine->>DB: BEGIN TX + SELECT innings FOR UPDATE
    Engine->>Engine: Apply MCC rules (extras, wicket, strike, over end)
    Engine->>DB: INSERT delivery, delivery_extras, wickets, audit_log
    Engine->>DB: UPDATE innings summary + recompute match stats if innings ended
    DB-->>Engine: COMMIT (Success)
    Engine->>WS: Broadcast committed scorecard_delta + state
    WS-->>Viewers: Push live score update (JSON)
    API-->>UI: 201 Created (Updated Match State)
```

### 3.3 Architectural Principles & Stack Justification
- **Layered Backend (`api` → `services`/`scoring` → `repositories` → `models`):** Prevents putting business logic in route handlers. The `scoring/` package is pure, testable Python domain logic separated from HTTP transport.
- **Hybrid ORM + Explicit SQL:** Use SQLAlchemy 2.0 ORM for clean CRUD and transactional writes, and **explicit parameterized SQL (CTEs & Window Functions)** in `repositories/analytics_repo.py` for Scorecards, Points Table, NRR, and Leaderboards — directly fulfilling the DBMS learning objective while keeping queries fast and inspectable.
- **React + Vite + Tailwind CSS:** Fast dev startup, clean modular component architecture (`components/common`, `components/match`, `components/charts`, `pages/public`, `pages/admin`, `pages/scorer`).
- **Docker Compose for PostgreSQL:** Guarantees identical PostgreSQL 16 setup across all 4 student machines; environment variables loaded via `.env` (with `.env.example` committed, `.env` gitignored).

### 3.4 Finalized Repository Structure

```text
npl-digital/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── assets/                 # Original NPL Digital logos, fallback avatars
│   │   ├── components/
│   │   │   ├── common/             # Navbar, Footer, Loader, EmptyState, ErrorBanner, Table
│   │   │   ├── match/              # MatchCard, LiveScoreHeader, ScorecardTable, CommentaryFeed
│   │   │   ├── scorer/             # BallInputPad, WicketModal, ExtrasSelector, CorrectionModal
│   │   │   └── charts/             # RunsPerOverChart, WormGraph, ComparisonBarChart
│   │   ├── context/                # AuthContext, Theme/SeasonContext
│   │   ├── hooks/                  # useLiveMatchWebSocket, useApiQuery
│   │   ├── layouts/                # PublicLayout, AdminLayout, ScorerLayout
│   │   ├── pages/
│   │   │   ├── public/             # Home, Teams, TeamDetail, Players, PlayerDetail, Matches, MatchDetail, Standings, Stats
│   │   │   ├── admin/              # AdminDashboard, ManageSeasons, ManageTeams, ManagePlayers, ManageMatches, ManageUsers
│   │   │   └── scorer/             # AssignedMatches, LiveScoringConsole
│   │   ├── services/               # apiClient.js (Axios), authService.js, matchService.js, statsService.js
│   │   ├── App.jsx
│   │   └── main.jsx
│   ├── package.json
│   └── .env.example
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   ├── v1/                 # seasons.py, teams.py, players.py, matches.py, standings.py, stats.py, auth.py, admin.py, scorer.py
│   │   │   └── ws/                 # live_score.py (WebSocket router + ConnectionManager)
│   │   ├── core/                   # config.py, security.py (JWT/Argon2/bcrypt), dependencies.py, exceptions.py
│   │   ├── database/               # session.py, base.py
│   │   ├── models/                 # SQLAlchemy ORM models (1 file per domain group)
│   │   ├── schemas/                # Pydantic v2 request/response DTOs
│   │   ├── repositories/           # SQLAlchemy + raw SQL query modules (analytics_repo.py, standings_repo.py)
│   │   ├── scoring/                # Pure cricket domain engine (rules.py, state_machine.py, engine.py, validator.py)
│   │   ├── services/               # match_service.py, stats_service.py, auth_service.py
│   │   └── main.py
│   ├── migrations/                 # Alembic versions
│   ├── sql/                        # Reference DDL, views, and documented analytical SQL scripts
│   ├── tests/
│   │   ├── unit/                   # Scoring engine edge cases, NRR calculator, strike rotation
│   │   ├── integration/            # PostgreSQL transactions, constraints, API + RBAC, WebSocket tests
│   │   └── conftest.py
│   ├── requirements.txt
│   └── .env.example
├── etl/
│   ├── extractors/                 # cricsheet_extractor.py, csv_extractor.py
│   ├── transformers/               # normalizer.py, player_matcher.py, validator.py
│   ├── loaders/                    # postgres_loader.py
│   ├── import_historical_data.py   # CLI entrypoint
│   └── tests/                      # Reconciliation tests against official scorecards
├── data/
│   ├── raw/                        # Untouched downloaded source files (gitignored if large)
│   ├── mappings/                   # team_name_aliases.json, player_aliases.json
│   ├── seed/                       # Minimal test seed data for local dev
│   └── import_reports/             # Generated JSON/Markdown import & validation reports
├── docs/                           # Architecture, ER diagrams, DB docs, API contract, QA reports
├── docker-compose.yml              # PostgreSQL 16 + optional pgAdmin
├── .gitignore
└── README.md
```

---

## STEP 6: Four-Member Task Allocation Matrix

To enable parallel development with minimal merge conflicts, each member owns distinct directories and collaborates through GitHub Pull Requests against locked contracts.

| Member | Primary Role | Owned Directories | Key Deliverables | Collaborates Closely With |
| :--- | :--- | :--- | :--- | :--- |
| **Member 1** | **Frontend Lead** | `frontend/src/components/`, `frontend/src/pages/public/`, `frontend/src/pages/admin/`, `frontend/src/layouts/` | NPL Digital design system, Homepage, Teams, Players, Match Centre, Live Scorecard UI, Points Table, Chart.js views, Admin UI, Scorer Pad UI | Member 2 (API & WS schemas), Member 4 (Chart payloads) |
| **Member 2** | **Backend & Scoring Lead** | `backend/app/api/`, `backend/app/core/`, `backend/app/scoring/`, `backend/app/services/`, `backend/tests/unit/` | FastAPI setup, JWT + RBAC, Admin CRUD APIs, **T20 Ball-by-Ball Scoring Engine**, Delivery Correction & Audit flow, WebSocket live broadcast, Scoring Unit Tests | Member 3 (DB transactions/models), Member 1 (API/WS contract) |
| **Member 3** | **Database & SQL Lead** | `backend/app/models/`, `backend/migrations/`, `backend/sql/`, `backend/app/repositories/`, `docs/database_*.md` | ER diagrams, 3NF PostgreSQL schema, Alembic migrations, Constraints & Indexes, Analytical SQL queries (Scorecards, FOW, Leaderboards), DB Integration & Constraint Tests | Member 2 (ORM & locks), Member 4 (ETL loading & stats queries) |
| **Member 4** | **Python ETL, Analytics & QA Lead** | `etl/`, `data/`, `backend/app/services/stats_service.py`, `backend/tests/integration/` | Historical NPL dataset sourcing & verification, Python ETL pipeline, Player/Team disambiguation, Points Table & NRR engine, Chart data prep, End-to-End & Regression QA | Member 3 (SQL views & schema), Member 1 (Charts & Stats UI) |

### Git Collaboration Rules
- `main` branch is protected (requires passing tests + at least 1 teammate review).
- Feature branches follow `feat/<member>-<module>` (e.g., `feat/m2-scoring-engine`, `feat/m3-schema-v1`).
- Any schema change requires a PR reviewed by **Member 3 + Member 2** before Alembic migration is merged.
- Any API contract change requires updating `docs/api_documentation.md` and notifying **Member 1**.

---

## STEP 7: Realistic 12-Week Implementation Roadmap

Each 2-week phase ends with a **Mandatory Development Quality Report** (per Section 16-J).

| Weeks | Phase | Member 1 (Frontend) | Member 2 (Backend) | Member 3 (Database) | Member 4 (ETL & QA) | Milestone Exit Gate |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1–2** | **Planning & Design** | UI wireframes, NPL Digital design system tokens (navy/blue/accent palette) | Finalize API & WebSocket contracts, cricket rules spec | Finalize ER diagrams, 3NF DDL, normalization docs | Audit Cricsheet / HF / Kaggle NPL datasets, build source inventory | Architecture, DB Schema & API Spec approved; Git repo ready |
| **3–4** | **Foundation** | Vite + React + Tailwind setup, Router, Layout shell, Axios client | FastAPI scaffold, `/health`, JWT Auth + RBAC, Season/Team/Player read APIs | Docker Postgres 16, Initial Alembic migration (all core tables), seed script | Seed data validator, pytest + Postgres test fixture setup | Full-stack vertical slice working: React reads real Postgres data via FastAPI |
| **5–6** | **Core Modules & Admin** | Homepage, Teams, Team Detail, Players, Player Detail, Match Centre, Admin Login & CRUD forms | Admin CRUD endpoints (Seasons, Teams, Players, Squads, Venues, Matches, Playing XI, Officials) | Indexes, SQL queries for Team/Player profiles, constraint tests | Historical ETL v1 (Seasons, Teams, Players, Matches metadata + alias mapping) | Admin can schedule matches & squads; Public portal shows real Teams/Players/Fixtures |
| **7–8** | **Ball-by-Ball Scoring Engine** | Scorer Console UI (ball pad, extras, dismissals, striker selection, undo/correct modal), Full Scorecard UI | **Scoring Engine state machine**, delivery transactions, idempotency, correction + audit logs, unit tests (20+ cricket rules) | `deliveries`/`extras`/`wickets` transaction lock tuning, Scorecard & FOW SQL CTEs | Historical ETL v2 (Innings + ball-by-ball deliveries + scorecard reconciliation tests) | All 20 cricket scoring edge-case tests pass; Historical NPL seasons imported & verified |
| **9–10** | **Live Updates & Analytics** | WebSocket hook with auto-reconnect, Live Match Centre, Points Table page, Stats Hub, 7 Chart.js visualizations | WebSocket Manager (`/ws/matches/{id}`), live snapshot hydration, broadcast on commit | Analytical SQL queries (Orange/Purple Cap, Head-to-Head, Manhattan/Worm), query plan (`EXPLAIN ANALYZE`) tuning | Points Table + official NRR calculator (all-out, DLS, NR, Super Over tests), Chart payload endpoints | Live ball entry updates open viewer browsers in <1s; Points Table & Stats verified against real scorecards |
| **11–12** | **QA, Security & Viva Prep** | Responsive mobile/tablet polish, loading/empty/error states, ESLint + prod build check | Security audit (CORS, RBAC, rate/input validation), concurrency race-condition tests | Backup/restore drill, migration up/down test, final DB documentation | Full E2E integration tests, regression suite, Final Release Checklist, demo script & viva deck | **100% Final Release Checklist passed**; Demo-ready platform |

---

## STEP 8: Module Dependencies & Parallel Development Map

```mermaid
flowchart LR
    DB["M3: PostgreSQL Schema\n& Alembic Migrations"] --> Auth["M2: JWT Auth & RBAC"]
    DB --> CoreRead["M2: Public Read APIs\n(Seasons/Teams/Players/Matches)"]
    DB --> ETL["M4: Historical NPL\nETL Pipeline"]

    Auth --> AdminAPI["M2: Admin CRUD APIs"]
    CoreRead --> PubUI["M1: Public Portal UI\n(Home/Teams/Players/Matches)"]
    AdminAPI --> AdminUI["M1: Admin Dashboard UI"]

    AdminAPI --> Scoring["M2: Ball-by-Ball\nScoring Engine"]
    DB --> Scoring
    Scoring --> ScorerUI["M1: Scorer Console UI"]
    Scoring --> WS["M2: WebSocket Live Engine"]
    WS --> LiveUI["M1: Live Scorecard UI"]

    Scoring --> Stats["M3+M4: SQL Analytics,\nPoints Table & NRR"]
    ETL --> Stats
    Stats --> ChartsUI["M1: Points Table &\nChart.js Analytics UI"]
```

### Parallel Workstreams (Who Can Work Without Waiting?)
- **Can start immediately (Weeks 3–4) in parallel:**
  - **M3** implements PostgreSQL DDL + migrations.
  - **M1** builds the NPL Digital design system, responsive layouts, and UI components against the locked JSON contract in `03_api_specification.md`.
  - **M2** implements FastAPI scaffolding, Pydantic schemas, JWT security, and pure-Python cricket rule unit tests (no DB required for pure rule tests!).
  - **M4** inspects and downloads external NPL datasets, writes cleaning/alias scripts, and builds NRR unit tests.
- **Hard Dependencies (Critical Path):**
  1. `Database Schema (M3)` → blocks real DB persistence for `Admin CRUD (M2)` and `ETL Loader (M4)`.
  2. `Scoring Engine (M2)` → blocks `Live WebSocket Updates (M2)` and `Live Scorer Console integration (M1)`.
  3. `Deliveries Schema + Seed/ETL Data (M3/M4)` → blocks real-data testing of `Points Table, NRR & Charts (M4/M1)`.

---

## STEP 9: External NPL Datasets & Data Sources Investigation Plan

Our initial research confirmed that **real, verifiable Nepal Premier League datasets already exist** across multiple open repositories. We will never fabricate match records; instead, Member 4 will audit and cross-verify these sources in Weeks 1–2:

| Priority | Source | Format & Coverage | Reliability / Provenance Tier | Investigation & Verification Actions |
| :--- | :--- | :--- | :--- | :--- |
| **1 (Primary)** | **Cricsheet** (`cricsheet.org` — Men's T20 domestic / Nepal Premier League + `people.csv` registry) | Structured ball-by-ball JSON/YAML with unique player registry IDs, exact extras breakdown, wickets, toss, officials, and match outcomes. | **Tier 1 — High (`historical_verified`)** | Check which NPL seasons (2024, 2025, 2026) are included; verify match counts (32 matches/season); map Cricsheet JSON schema directly to our `deliveries`, `delivery_extras`, and `wickets` tables. |
| **2 (Secondary)** | **Hugging Face** (`samarpanrai/Nepal-Premier-League-ball-by-ball`) & **GitHub** (`samarpan-rai11/Nepal-Premier-League-NPL-Analysis`) | Tabular CSVs (`NPL_matches.csv`, `NPL_final.csv`) covering inaugural season ball-by-ball and match metadata. | **Tier 2 — Community (`historical_provisional` until reconciled)** | Inspect column definitions, missing values, extras attribution, and cross-check every match total/wicket count against ESPNcricinfo/CAN official scorecards before promoting to `verified`. |
| **3 (Secondary)** | **Kaggle** (*Nepal Premier League (2024-2025): Ball-by-Ball* & *Nepal Premier League 2025/26 Dataset*) | Match summaries, batting/bowling scorecards, and delivery CSVs across Seasons 1–2. | **Tier 2 — Community (`historical_provisional`)** | Audit licensing, check whether Season 2 (2025) ball-by-ball data fills any gaps not yet in Cricsheet, and reconcile team/player name variants. |
| **4 (Reference)** | **GitHub** (`Diwash17/Nepal-Premier-League-Data`, `sangampaudel530/Nepal-Premier-League-2024-Analysis`) & Official CAN / ESPNcricinfo Scorecards | Summary statistics, squad lists, player roles, batting/bowling styles, and official scorecards. | **Reference / Ground Truth for Validation** | Use to enrich player metadata (`batting_style`, `bowling_style`, `nationality`, `playing_role`) not present in Cricsheet JSON, and as ground truth for automated ETL reconciliation assertions. |

### ETL Verification Protocol (Mandatory Before Loading)
For every imported match, the Python ETL pipeline will run **automated reconciliation checks**:
1. Sum of imported delivery runs per innings == Official innings total runs.
2. Count of `counts_as_team_wicket = TRUE` records == Official innings wickets lost.
3. Count of `is_legal_delivery = TRUE` records == Official overs bowled (e.g., `19.4` overs = `118` legal balls).
4. Sum of batter runs + sum of extras == Innings total runs.
5. Any mismatch flags the match in `data/import_reports/<run_id>.json` and prevents silent corruption.

---

## STEP 10: Approval Checklist & Key Decisions Before Coding

Before we generate the project scaffold, Docker setup, and Alembic migrations, please review this blueprint along with:
- **Database Design & SQL Specification:** [02_database_design.md](file:///C:/Users/msdsa/.gemini/antigravity/brain/fb222143-6d50-4d29-a966-6294a0ba3400/02_database_design.md)
- **REST & WebSocket API Contract:** [03_api_specification.md](file:///C:/Users/msdsa/.gemini/antigravity/brain/fb222143-6d50-4d29-a966-6294a0ba3400/03_api_specification.md)

### Decisions Needed From Your Team
1. **PostgreSQL Setup:** Are you happy using **Docker Compose** (`postgres:16-alpine` + optional `pgAdmin`) as the default local DB setup (since Docker is already installed on this machine), with `.env` support for native PostgreSQL if a teammate prefers it?
2. **React Build Tool:** Confirm **Vite + React + Tailwind CSS** (faster and modern compared to deprecated Create React App).
3. **Database Schema Scope:** Are you comfortable with the added tables (`season_teams`, `match_scorers`, `officials`, `delivery_audit_logs`, `data_sources`, `import_runs`) and merging `news` + `announcements` into one categorized `announcements` table?
4. **DLS Handling:** Confirm our pragmatic approach — scorers can enter official **DLS revised target & revised overs** directly on the innings (used accurately in Live Chase & NRR calculations) rather than trying to reverse-engineer the proprietary ICC DLS Stern table.

Once you approve, our **first incremental build milestone (Weeks 3–4 Foundation)** will initialize the repo structure, Docker PostgreSQL 16, Alembic initial migration, FastAPI health/auth skeleton, and React + Tailwind shell — verifying every layer with automated tests before moving on!
