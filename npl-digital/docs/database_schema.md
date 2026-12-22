# NPL Digital — Database Design & Relational Schema (Step 4)

This document provides the complete PostgreSQL 16 relational database design for **NPL Digital**, fulfilling all requirements of **Section 6** and **Step 4** with academic DBMS rigor and production-grade cricket integrity.

---

## 1. Conceptual ER Diagram

```mermaid
flowchart TB
    Season["Season"]
    Team["Team"]
    Player["Player"]
    Venue["Venue"]
    Official["Official"]
    User["User & Role"]
    Match["Match"]
    Innings["Innings"]
    Delivery["Delivery"]
    Extra["Delivery Extra"]
    Wicket["Wicket"]
    Audit["Delivery Audit Log"]
    Stats["Derived Match Stats\n(Player & Team)"]
    DataSource["Data Source &\nImport Run"]
    Announcement["Announcement"]

    Season ---|"participates in (M:N)"| Team
    Season ---|"registers squad (M:N)"| Player
    Team ---|"registers squad (M:N)"| Player
    Season ---|"hosts (1:N)"| Match
    Venue ---|"hosts (1:N)"| Match
    Team ---|"plays as Team1/Team2 (1:N)"| Match
    Match ---|"Playing XI / Subs (M:N)"| Player
    Match ---|"officiated by (M:N)"| Official
    User ---|"assigned to score (M:N)"| Match
    Match ---|"consists of (1:N)"| Innings
    Innings ---|"contains ordered (1:N)"| Delivery
    Delivery ---|"incurs 0..N"| Extra
    Delivery ---|"results in 0..N"| Wicket
    Delivery ---|"tracked by (1:N)"| Audit
    Match ---|"summarized in (1:N)"| Stats
    DataSource ---|"proves provenance of (1:N)"| Match
    User ---|"publishes (1:N)"| Announcement
```

---

## 2. Logical ER Diagram (Normalized Relational Model)

```mermaid
erDiagram
    ROLES ||--o{ USERS : "assigns"
    USERS ||--o{ MATCH_SCORERS : "assigned_to"
    USERS ||--o{ ANNOUNCEMENTS : "authors"
    USERS ||--o{ DELIVERY_AUDIT_LOGS : "performs"

    DATA_SOURCES ||--o{ IMPORT_RUNS : "executes"
    DATA_SOURCES ||--o{ MATCHES : "originates"

    SEASONS ||--o{ SEASON_TEAMS : "includes"
    TEAMS ||--o{ SEASON_TEAMS : "competes_as"
    PLAYERS ||--o{ SEASON_TEAMS : "captains"
    VENUES ||--o{ SEASON_TEAMS : "home_ground"

    SEASON_TEAMS ||--o{ TEAM_SQUADS : "has_roster"
    PLAYERS ||--o{ TEAM_SQUADS : "member_of"

    SEASONS ||--o{ MATCHES : "schedules"
    VENUES ||--o{ MATCHES : "hosts"
    TEAMS ||--o{ MATCHES : "team1_or_team2"

    MATCHES ||--o{ MATCH_OFFICIALS : "has"
    OFFICIALS ||--o{ MATCH_OFFICIALS : "officiates"
    MATCHES ||--o{ MATCH_SCORERS : "scored_by"
    MATCHES ||--o{ MATCH_PLAYERS : "playing_xi"
    PLAYERS ||--o{ MATCH_PLAYERS : "plays_in"

    MATCHES ||--o{ INNINGS : "has"
    INNINGS ||--o{ DELIVERIES : "contains"
    PLAYERS ||--o{ DELIVERIES : "striker_nonstriker_bowler"
    DELIVERIES ||--o{ DELIVERY_EXTRAS : "has_extras"
    DELIVERIES ||--o{ WICKETS : "causes"
    DELIVERIES ||--o{ DELIVERY_AUDIT_LOGS : "audited_by"

    MATCHES ||--o{ PLAYER_MATCH_STATISTICS : "aggregates"
    PLAYERS ||--o{ PLAYER_MATCH_STATISTICS : "earns"
    MATCHES ||--o{ TEAM_MATCH_STATISTICS : "aggregates"
    TEAMS ||--o{ TEAM_MATCH_STATISTICS : "earns"
```

---

## 3. Normalization Analysis (1NF → 2NF → 3NF & Pragmatic Derived Tables)

### Why Our Core Schema Achieves Third Normal Form (3NF)
1. **First Normal Form (1NF — Atomic Values & No Repeating Groups):**
   - Instead of storing `"wide:1, bye:4"` as a comma-separated string or fixed `wide_runs, noball_runs, bye_runs...` columns on `deliveries`, extras are normalized into `delivery_extras` (1 row per extra type on a delivery).
   - Instead of storing Playing XI as an array of 11 columns (`player1..player11`), `match_players` stores one atomic row per player per match.
   - Multiple umpires/referees are normalized into `officials` + `match_officials`.
2. **Second Normal Form (2NF — No Partial Dependencies on Composite Keys):**
   - All entities use single surrogate primary keys (`BIGSERIAL` / `SERIAL`) alongside natural `UNIQUE` constraints (e.g., `UNIQUE (season_id, team_id)` on `season_teams`). Attributes like `player.nationality` or `team.city` live strictly on `players` and `teams`, never repeated on `team_squads` or `match_players`.
3. **Third Normal Form (3NF — No Transitive Dependencies):**
   - Per-season attributes of a team (captain, coach, season display name such as *Kathmandu Gorkhas* vs *Kathmandu Gurkhas*) depend on `(season_id, team_id)` → isolated in `season_teams`.
   - Squad membership depends on `(season_team_id, player_id)` → isolated in `team_squads` so a player changing teams across seasons never overwrites historical team links.
   - Dismissal details (fielder1, fielder2, dismissal type, bowler credit) only apply when a wicket occurs → isolated in `wickets`, avoiding 8+ nullable columns on 95% of `deliveries` rows.
   - Fall of Wickets (`v_fall_of_wickets`) is exposed as a **SQL View** over `wickets` + `deliveries`, eliminating redundant storage of score-at-fall across two tables.

### Deliberate Performance Optimization: Source-of-Truth vs. Derived Summary Tables
- **Single Source of Truth:** `deliveries`, `delivery_extras`, and `wickets` (active rows) are the authoritative cricket ledger.
- **Controlled Read-Optimized Tables:** `player_match_statistics` and `team_match_statistics` (plus live counters `total_runs`, `total_wickets`, `legal_balls_bowled` on `innings`) are **system-maintained derived caches** updated **only** inside PostgreSQL transactions by the Scoring Engine or ETL Loader.
- **Academic Justification:** Computing tournament-wide Orange Cap / Purple Cap / Points Table across 3+ seasons (~25,000+ deliveries) via raw delivery scans works well on PostgreSQL with indexes, *and* maintaining per-match summary rows makes dashboard/analytics queries sub-5ms while allowing a reconciliation test (`SUM(deliveries) == team_match_statistics`) to continuously prove zero drift.

---

## 4. Detailed Table-by-Table Specification (21 Tables + 2 Views)

### Group A: Authentication & Authorization

#### 1. `roles`
- **Purpose:** Defines RBAC roles (`admin`, `scorer`).
- **Columns & Types:** `role_id SMALLSERIAL`, `name VARCHAR(32) NOT NULL`, `description TEXT`.
- **PK:** `role_id` | **FKs:** None | **Unique:** `(name)` | **Checks:** `name IN ('admin', 'scorer')`.
- **Relationships:** `1:N` with `users`.
- **Indexes:** Automatic PK + Unique index on `name`.

#### 2. `users`
- **Purpose:** Stores authenticated administrators and scorers (never public viewers).
- **Columns & Types:** `user_id SERIAL`, `role_id SMALLINT NOT NULL`, `username VARCHAR(50) NOT NULL`, `email VARCHAR(255) NOT NULL`, `password_hash VARCHAR(255) NOT NULL`, `full_name VARCHAR(120) NOT NULL`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`, `last_login_at TIMESTAMPTZ`.
- **PK:** `user_id` | **FKs:** `role_id → roles(role_id) ON DELETE RESTRICT`.
- **Unique:** `(username)`, `(email)` | **Checks:** `char_length(username) >= 3`.
- **Relationships:** `N:1` `roles`; `1:N` `match_scorers`, `announcements`, `delivery_audit_logs`.
- **Indexes:** `idx_users_role_id (role_id)`.

---

### Group B: Data Provenance & ETL Tracking

#### 3. `data_sources`
- **Purpose:** Tracks external historical datasets (Cricsheet, Kaggle, Hugging Face) and live platform scoring for full data provenance.
- **Columns & Types:** `data_source_id SMALLSERIAL`, `code VARCHAR(50) NOT NULL`, `name VARCHAR(150) NOT NULL`, `source_type VARCHAR(30) NOT NULL`, `source_url TEXT`, `trust_level VARCHAR(20) NOT NULL`, `notes TEXT`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `data_source_id` | **Unique:** `(code)`.
- **Checks:** `source_type IN ('live_platform', 'cricsheet', 'kaggle', 'huggingface', 'github', 'official_manual')`, `trust_level IN ('verified', 'provisional', 'unverified')`.
- **Indexes:** Unique on `code`.

#### 4. `import_runs`
- **Purpose:** Records every historical ETL execution and its summary metrics for repeatability and auditing.
- **Columns & Types:** `import_run_id SERIAL`, `data_source_id SMALLINT NOT NULL`, `started_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`, `completed_at TIMESTAMPTZ`, `status VARCHAR(20) NOT NULL`, `records_processed INT NOT NULL DEFAULT 0`, `records_imported INT NOT NULL DEFAULT 0`, `records_skipped INT NOT NULL DEFAULT 0`, `error_count INT NOT NULL DEFAULT 0`, `report_path TEXT`, `initiated_by INT`.
- **PK:** `import_run_id` | **FKs:** `data_source_id → data_sources`, `initiated_by → users(user_id) ON DELETE SET NULL`.
- **Checks:** `status IN ('running', 'completed', 'completed_with_errors', 'failed')`, all counts `>= 0`.
- **Indexes:** `idx_import_runs_source (data_source_id, started_at DESC)`.

---

### Group C: Tournament Management

#### 5. `seasons`
- **Purpose:** Represents each NPL edition (e.g., NPL 2024, NPL 2025, NPL 2026, future seasons) and its scoring rules.
- **Columns & Types:** `season_id SERIAL`, `name VARCHAR(100) NOT NULL`, `year SMALLINT NOT NULL`, `start_date DATE NOT NULL`, `end_date DATE NOT NULL`, `default_overs SMALLINT NOT NULL DEFAULT 20`, `points_for_win SMALLINT NOT NULL DEFAULT 2`, `points_for_tie SMALLINT NOT NULL DEFAULT 1`, `points_for_no_result SMALLINT NOT NULL DEFAULT 1`, `status VARCHAR(20) NOT NULL DEFAULT 'upcoming'`, `champion_team_id INT`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `season_id` | **FKs:** `champion_team_id → teams(team_id) ON DELETE SET NULL`.
- **Unique:** `(name)`, `(year)` | **Checks:** `end_date >= start_date`, `default_overs BETWEEN 1 AND 50`, `status IN ('upcoming', 'ongoing', 'completed')`.
- **Indexes:** `idx_seasons_year (year DESC)`.

#### 6. `venues`
- **Purpose:** Cricket grounds hosting NPL matches (e.g., TU International Cricket Ground, Kirtipur).
- **Columns & Types:** `venue_id SERIAL`, `name VARCHAR(150) NOT NULL`, `city VARCHAR(100) NOT NULL`, `country VARCHAR(80) NOT NULL DEFAULT 'Nepal'`, `capacity INT`, `pitch_type VARCHAR(50)`, `timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Kathmandu'`.
- **PK:** `venue_id` | **Unique:** `(name, city)` | **Checks:** `capacity IS NULL OR capacity > 0`.
- **Indexes:** `idx_venues_city (city)`.

#### 7. `teams`
- **Purpose:** Permanent franchise master records across seasons.
- **Columns & Types:** `team_id SERIAL`, `name VARCHAR(100) NOT NULL`, `short_name VARCHAR(10) NOT NULL`, `city VARCHAR(100) NOT NULL`, `logo_url TEXT`, `primary_color VARCHAR(7)`, `secondary_color VARCHAR(7)`, `description TEXT`, `founded_year SMALLINT`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `team_id` | **Unique:** `(name)`, `(short_name)` | **Checks:** `primary_color IS NULL OR primary_color ~ '^#[0-9A-Fa-f]{6}$'`.
- **Indexes:** Unique on `short_name`.

#### 8. `players`
- **Purpose:** Master profile of every domestic and international cricketer.
- **Columns & Types:** `player_id SERIAL`, `full_name VARCHAR(120) NOT NULL`, `short_name VARCHAR(60)`, `date_of_birth DATE`, `nationality VARCHAR(80) NOT NULL`, `playing_role VARCHAR(30) NOT NULL`, `batting_style VARCHAR(20)`, `bowling_style VARCHAR(40)`, `photo_url TEXT`, `cricsheet_id VARCHAR(32)`, `bio TEXT`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `player_id` | **Unique:** `(cricsheet_id)` (nullable unique in Postgres allows multiple NULLs!).
- **Checks:** `playing_role IN ('batter', 'bowler', 'all_rounder', 'wicketkeeper_batter')`, `batting_style IS NULL OR batting_style IN ('right_hand', 'left_hand')`.
- **Indexes:** `idx_players_full_name (LOWER(full_name))`, `idx_players_nationality (nationality)`, `idx_players_role (playing_role)`.

#### 9. `season_teams`
- **Purpose:** Junction between `seasons` and `teams`; captures season-specific captain, coach, and franchise display name variants (e.g., Kathmandu Gorkhas / Gurkhas).
- **Columns & Types:** `season_team_id SERIAL`, `season_id INT NOT NULL`, `team_id INT NOT NULL`, `season_display_name VARCHAR(100) NOT NULL`, `captain_player_id INT`, `head_coach VARCHAR(100)`, `home_venue_id INT`.
- **PK:** `season_team_id` | **FKs:** `season_id → seasons`, `team_id → teams`, `captain_player_id → players`, `home_venue_id → venues`.
- **Unique:** `(season_id, team_id)` | **Indexes:** `idx_season_teams_season (season_id)`, `idx_season_teams_team (team_id)`.

#### 10. `team_squads`
- **Purpose:** Maps players to a team for a specific season (supports player transfers across seasons and mid-season replacements).
- **Columns & Types:** `squad_id SERIAL`, `season_team_id INT NOT NULL`, `player_id INT NOT NULL`, `jersey_number SMALLINT`, `acquisition_type VARCHAR(25) DEFAULT 'auction'`, `is_overseas BOOLEAN NOT NULL DEFAULT FALSE`, `is_active_in_squad BOOLEAN NOT NULL DEFAULT TRUE`, `joined_date DATE`, `left_date DATE`.
- **PK:** `squad_id` | **FKs:** `season_team_id → season_teams ON DELETE CASCADE`, `player_id → players ON DELETE RESTRICT`.
- **Unique:** `(season_team_id, player_id)` | **Checks:** `jersey_number IS NULL OR jersey_number BETWEEN 0 AND 999`, `acquisition_type IN ('marquee', 'retained', 'auction', 'overseas', 'replacement', 'draft')`, `left_date IS NULL OR joined_date IS NULL OR left_date >= joined_date`.
- **Indexes:** `idx_team_squads_player (player_id)`.

---

### Group D: Match Management

#### 11. `matches`
- **Purpose:** Core fixture, toss, schedule, status, result, and provenance record for every NPL match.
- **Columns & Types:** `match_id SERIAL`, `season_id INT NOT NULL`, `match_number SMALLINT NOT NULL`, `stage VARCHAR(20) NOT NULL DEFAULT 'league'`, `venue_id INT NOT NULL`, `team1_id INT NOT NULL`, `team2_id INT NOT NULL`, `scheduled_start_utc TIMESTAMPTZ NOT NULL`, `scheduled_overs SMALLINT NOT NULL DEFAULT 20`, `status VARCHAR(20) NOT NULL DEFAULT 'scheduled'`, `toss_winner_team_id INT`, `toss_decision VARCHAR(10)`, `result_type VARCHAR(20)`, `winner_team_id INT`, `win_margin_runs SMALLINT`, `win_margin_wickets SMALLINT`, `player_of_match_id INT`, `result_summary VARCHAR(255)`, `data_source_id SMALLINT NOT NULL`, `external_match_id VARCHAR(100)`, `provenance_status VARCHAR(20) NOT NULL DEFAULT 'verified'`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `match_id` | **FKs:** `season_id → seasons`, `venue_id → venues`, `team1_id → teams`, `team2_id → teams`, `toss_winner_team_id → teams`, `winner_team_id → teams`, `player_of_match_id → players`, `data_source_id → data_sources`.
- **Unique:** `(season_id, match_number)`, `(data_source_id, external_match_id)` (prevents duplicate ETL imports!).
- **Checks:**
  - `team1_id <> team2_id`
  - `stage IN ('league', 'qualifier_1', 'eliminator', 'qualifier_2', 'final', 'warm_up')`
  - `status IN ('scheduled', 'toss', 'live', 'innings_break', 'completed', 'no_result', 'abandoned')`
  - `toss_winner_team_id IS NULL OR toss_winner_team_id IN (team1_id, team2_id)`
  - `toss_decision IS NULL OR toss_decision IN ('bat', 'bowl')`
  - `winner_team_id IS NULL OR winner_team_id IN (team1_id, team2_id)`
  - `result_type IS NULL OR result_type IN ('normal', 'dls', 'super_over', 'tie', 'no_result', 'abandoned')`
  - `NOT (win_margin_runs IS NOT NULL AND win_margin_wickets IS NOT NULL)`
  - `provenance_status IN ('verified', 'provisional', 'unverified')`
- **Indexes:** `idx_matches_season_status (season_id, status)`, `idx_matches_scheduled (scheduled_start_utc DESC)`, `idx_matches_teams (team1_id, team2_id)`.

#### 12. `officials`
- **Purpose:** Master directory of umpires and match referees.
- **Columns & Types:** `official_id SERIAL`, `full_name VARCHAR(120) NOT NULL`, `nationality VARCHAR(80)`, `cricsheet_id VARCHAR(32)`.
- **PK:** `official_id` | **Unique:** `(cricsheet_id)`.

#### 13. `match_officials`
- **Purpose:** Assigns umpires and referees to a match.
- **Columns & Types:** `match_official_id SERIAL`, `match_id INT NOT NULL`, `official_id INT NOT NULL`, `role VARCHAR(30) NOT NULL`.
- **PK:** `match_official_id` | **FKs:** `match_id → matches ON DELETE CASCADE`, `official_id → officials`.
- **Unique:** `(match_id, official_id, role)` | **Checks:** `role IN ('on_field_umpire', 'third_umpire', 'match_referee', 'reserve_umpire')`.

#### 14. `match_scorers`
- **Purpose:** Authorizes specific Scorer user accounts to score specific matches (RBAC scope enforcement).
- **Columns & Types:** `match_scorer_id SERIAL`, `match_id INT NOT NULL`, `user_id INT NOT NULL`, `assigned_by INT`, `assigned_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `match_scorer_id` | **FKs:** `match_id → matches ON DELETE CASCADE`, `user_id → users ON DELETE CASCADE`, `assigned_by → users ON DELETE SET NULL`.
- **Unique:** `(match_id, user_id)` | **Indexes:** `idx_match_scorers_user (user_id)`.

#### 15. `match_players`
- **Purpose:** Declares each team's Playing XI (and concussion/impact substitutes) for a match.
- **Columns & Types:** `match_player_id SERIAL`, `match_id INT NOT NULL`, `team_id INT NOT NULL`, `player_id INT NOT NULL`, `is_playing_xi BOOLEAN NOT NULL DEFAULT TRUE`, `is_captain BOOLEAN NOT NULL DEFAULT FALSE`, `is_wicketkeeper BOOLEAN NOT NULL DEFAULT FALSE`, `batting_position SMALLINT`, `is_substitute BOOLEAN NOT NULL DEFAULT FALSE`, `replaced_player_id INT`.
- **PK:** `match_player_id` | **FKs:** `match_id → matches ON DELETE CASCADE`, `team_id → teams`, `player_id → players`, `replaced_player_id → players`.
- **Unique:** `(match_id, player_id)` | **Checks:** `batting_position IS NULL OR batting_position BETWEEN 1 AND 12`.
- **Indexes:** `idx_match_players_match_team (match_id, team_id)`, `idx_match_players_player (player_id)`.

---

### Group E: Ball-by-Ball Scoring Engine (Core Transactional Ledger)

#### 16. `innings`
- **Purpose:** Represents each innings in a match (1, 2, plus 3/4/5/6 for Super Overs), including DLS target revisions and transactionally synchronized live totals.
- **Columns & Types:** `innings_id SERIAL`, `match_id INT NOT NULL`, `innings_number SMALLINT NOT NULL`, `is_super_over BOOLEAN NOT NULL DEFAULT FALSE`, `batting_team_id INT NOT NULL`, `bowling_team_id INT NOT NULL`, `max_legal_balls SMALLINT NOT NULL DEFAULT 120`, `target_runs SMALLINT`, `is_dls_revised BOOLEAN NOT NULL DEFAULT FALSE`, `dls_par_score SMALLINT`, `status VARCHAR(20) NOT NULL DEFAULT 'not_started'`, `completion_reason VARCHAR(25)`, `total_runs SMALLINT NOT NULL DEFAULT 0`, `total_wickets SMALLINT NOT NULL DEFAULT 0`, `legal_balls_bowled SMALLINT NOT NULL DEFAULT 0`, `current_striker_id INT`, `current_non_striker_id INT`, `current_bowler_id INT`, `state_version INT NOT NULL DEFAULT 0`, `started_at TIMESTAMPTZ`, `ended_at TIMESTAMPTZ`.
- **PK:** `innings_id` | **FKs:** `match_id → matches ON DELETE CASCADE`, `batting_team_id → teams`, `bowling_team_id → teams`, `current_striker_id → players`, `current_non_striker_id → players`, `current_bowler_id → players`.
- **Unique:** `(match_id, innings_number)` + Partial Unique Index `uq_single_live_innings ON innings(match_id) WHERE status = 'in_progress'` (guarantees a match never has two simultaneous active innings!).
- **Checks:**
  - `batting_team_id <> bowling_team_id`
  - `innings_number >= 1`
  - `max_legal_balls BETWEEN 6 AND 300`
  - `total_runs >= 0`, `total_wickets BETWEEN 0 AND 10`, `legal_balls_bowled >= 0`
  - `status IN ('not_started', 'in_progress', 'completed', 'abandoned')`
  - `completion_reason IS NULL OR completion_reason IN ('all_out', 'overs_completed', 'target_chased', 'abandoned', 'forfeited')`
- **Indexes:** `idx_innings_match (match_id)`, `idx_innings_batting_team (batting_team_id)`.

#### 17. `deliveries`
- **Purpose:** Atomic ledger of every ball bowled (and standalone penalty events) in an innings.
- **Columns & Types:** `delivery_id BIGSERIAL`, `innings_id INT NOT NULL`, `innings_sequence INT NOT NULL`, `event_type VARCHAR(15) NOT NULL DEFAULT 'delivery'`, `over_number SMALLINT NOT NULL`, `ball_in_over SMALLINT NOT NULL`, `legal_ball_in_over SMALLINT`, `striker_id INT NOT NULL`, `non_striker_id INT NOT NULL`, `bowler_id INT NOT NULL`, `batter_runs SMALLINT NOT NULL DEFAULT 0`, `extra_runs SMALLINT NOT NULL DEFAULT 0`, `total_runs SMALLINT NOT NULL DEFAULT 0`, `bowler_conceded_runs SMALLINT NOT NULL DEFAULT 0`, `is_legal_delivery BOOLEAN NOT NULL DEFAULT TRUE`, `counts_as_ball_faced BOOLEAN NOT NULL DEFAULT TRUE`, `is_boundary_four BOOLEAN NOT NULL DEFAULT FALSE`, `is_boundary_six BOOLEAN NOT NULL DEFAULT FALSE`, `commentary TEXT`, `idempotency_key VARCHAR(64)`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`, `recorded_by INT`, `recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`, `voided_by INT`, `voided_at TIMESTAMPTZ`, `void_reason TEXT`.
- **PK:** `delivery_id` | **FKs:** `innings_id → innings ON DELETE CASCADE`, `striker_id → players`, `non_striker_id → players`, `bowler_id → players`, `recorded_by → users`, `voided_by → users`.
- **Unique Constraints (Partial Indexes for Active Rows):**
  - `uq_deliveries_active_seq ON deliveries (innings_id, innings_sequence) WHERE is_active = TRUE`
  - `uq_deliveries_active_over_ball ON deliveries (innings_id, over_number, ball_in_over) WHERE is_active = TRUE`
  - `uq_deliveries_idempotency ON deliveries (innings_id, idempotency_key) WHERE idempotency_key IS NOT NULL`
- **Checks:**
  - `striker_id <> non_striker_id`
  - `over_number >= 1`, `ball_in_over >= 1`
  - `legal_ball_in_over IS NULL OR legal_ball_in_over BETWEEN 1 AND 6`
  - `(is_legal_delivery = TRUE AND legal_ball_in_over IS NOT NULL) OR (is_legal_delivery = FALSE AND legal_ball_in_over IS NULL)`
  - `batter_runs >= 0`, `extra_runs >= 0`, `total_runs = batter_runs + extra_runs`, `bowler_conceded_runs BETWEEN 0 AND total_runs`
  - `NOT (is_boundary_four AND is_boundary_six)`
  - `event_type IN ('delivery', 'penalty')`
- **Indexes:** `idx_deliveries_innings_active (innings_id, innings_sequence) WHERE is_active = TRUE`, `idx_deliveries_striker (striker_id) WHERE is_active = TRUE`, `idx_deliveries_bowler (bowler_id) WHERE is_active = TRUE`.

#### 18. `delivery_extras`
- **Purpose:** Normalized extras breakdown per delivery; supports composite extras (e.g., No-Ball + 4 Byes).
- **Columns & Types:** `delivery_extra_id BIGSERIAL`, `delivery_id BIGINT NOT NULL`, `extra_type VARCHAR(15) NOT NULL`, `runs SMALLINT NOT NULL`, `charged_to_bowler BOOLEAN NOT NULL`.
- **PK:** `delivery_extra_id` | **FKs:** `delivery_id → deliveries ON DELETE CASCADE`.
- **Unique:** `(delivery_id, extra_type)` | **Checks:** `extra_type IN ('wide', 'no_ball', 'bye', 'leg_bye', 'penalty')`, `runs > 0`, `(extra_type IN ('wide', 'no_ball') AND charged_to_bowler = TRUE) OR (extra_type IN ('bye', 'leg_bye', 'penalty') AND charged_to_bowler = FALSE)`.
- **Indexes:** `idx_delivery_extras_delivery (delivery_id)`.

#### 19. `wickets`
- **Purpose:** Records every dismissal event tied to a delivery, including bowler credit, team-wicket impact, fielder assists, and fall-of-wicket snapshot.
- **Columns & Types:** `wicket_id BIGSERIAL`, `delivery_id BIGINT NOT NULL`, `innings_id INT NOT NULL`, `wicket_number SMALLINT`, `dismissed_player_id INT NOT NULL`, `dismissal_type VARCHAR(30) NOT NULL`, `bowler_id INT`, `fielder1_player_id INT`, `fielder2_player_id INT`, `credited_to_bowler BOOLEAN NOT NULL`, `counts_as_team_wicket BOOLEAN NOT NULL DEFAULT TRUE`, `team_score_at_fall SMALLINT NOT NULL`, `legal_balls_at_fall SMALLINT NOT NULL`, `is_active BOOLEAN NOT NULL DEFAULT TRUE`.
- **PK:** `wicket_id` | **FKs:** `delivery_id → deliveries ON DELETE CASCADE`, `innings_id → innings ON DELETE CASCADE`, `dismissed_player_id → players`, `bowler_id → players`, `fielder1_player_id → players`, `fielder2_player_id → players`.
- **Unique:** Partial unique index `uq_active_wicket_num ON wickets (innings_id, wicket_number) WHERE is_active = TRUE AND counts_as_team_wicket = TRUE`.
- **Checks:**
  - `dismissal_type IN ('bowled', 'caught', 'caught_and_bowled', 'lbw', 'run_out', 'stumped', 'hit_wicket', 'retired_out', 'retired_hurt', 'obstructing_the_field', 'hit_the_ball_twice', 'timed_out')`
  - `wicket_number IS NULL OR wicket_number BETWEEN 1 AND 10`
  - `(dismissal_type = 'retired_hurt' AND counts_as_team_wicket = FALSE AND credited_to_bowler = FALSE) OR (dismissal_type <> 'retired_hurt')`
  - `NOT (dismissal_type IN ('run_out', 'retired_out', 'retired_hurt', 'obstructing_the_field', 'hit_the_ball_twice', 'timed_out') AND credited_to_bowler = TRUE)`
- **Indexes:** `idx_wickets_innings_active (innings_id, wicket_number) WHERE is_active = TRUE`, `idx_wickets_bowler (bowler_id) WHERE is_active = TRUE AND credited_to_bowler = TRUE`, `idx_wickets_dismissed (dismissed_player_id) WHERE is_active = TRUE`.

#### 20. `delivery_audit_logs`
- **Purpose:** Immutable audit trail for every scorer creation, correction, or voiding operation.
- **Columns & Types:** `audit_id BIGSERIAL`, `delivery_id BIGINT NOT NULL`, `innings_id INT NOT NULL`, `action VARCHAR(15) NOT NULL`, `previous_state JSONB`, `new_state JSONB`, `reason TEXT`, `performed_by INT NOT NULL`, `performed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `audit_id` | **FKs:** `delivery_id → deliveries`, `innings_id → innings`, `performed_by → users`.
- **Checks:** `action IN ('create', 'correct', 'void')`.
- **Indexes:** `idx_audit_innings_time (innings_id, performed_at DESC)`.

---

### Group F: Derived Statistics & Content

#### 21. `player_match_statistics` & `team_match_statistics` (System-Maintained Summary Tables)
- **`player_match_statistics`:** `(match_id, player_id, team_id, is_super_over)` UNIQUE; stores derived `runs_scored`, `balls_faced`, `fours`, `sixes`, `is_dismissed`, `batting_position`, `balls_bowled`, `maidens`, `runs_conceded`, `wickets_taken`, `wides_bowled`, `noballs_bowled`, `catches`, `stumpings`, `run_outs`. Strictly recomputed from active `deliveries`/`wickets` (never manually edited).
- **`team_match_statistics`:** `(match_id, team_id)` UNIQUE; stores derived `runs_scored`, `wickets_lost`, `legal_balls_faced`, `nrr_runs_scored`, `nrr_balls_faced`, `nrr_runs_conceded`, `nrr_balls_bowled`, `is_all_out`, `highest_partnership`, `fours`, `sixes`, `extras_conceded`.
  - *Why `nrr_runs_*` & `nrr_balls_*`?* They cleanly capture the ICC all-out rule (`nrr_balls_faced = max_legal_balls` when `is_all_out = TRUE`) and DLS adjusted targets (`nrr_runs_scored = target - 1`), making the Points Table SQL fast, crystal clear, and 100% auditable!

#### 22. `announcements`
- **Purpose:** Stores tournament news, official announcements, and match reports (Module K).
- **Columns & Types:** `announcement_id SERIAL`, `season_id INT`, `title VARCHAR(200) NOT NULL`, `slug VARCHAR(220) NOT NULL`, `category VARCHAR(25) NOT NULL DEFAULT 'announcement'`, `summary TEXT`, `content TEXT NOT NULL`, `cover_image_url TEXT`, `is_published BOOLEAN NOT NULL DEFAULT FALSE`, `published_at TIMESTAMPTZ`, `author_id INT NOT NULL`, `created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`, `updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()`.
- **PK:** `announcement_id` | **FKs:** `season_id → seasons ON DELETE SET NULL`, `author_id → users`.
- **Unique:** `(slug)` | **Checks:** `category IN ('news', 'announcement', 'match_report', 'schedule_update')`.
- **Indexes:** `idx_announcements_published (is_published, published_at DESC)`.

### Logical Views
- **`v_fall_of_wickets`:** Projects active team wickets ordered by `(innings_id, wicket_number)` with batter name, dismissal summary, team score, and formatted overs (`CONCAT(legal_balls_at_fall / 6, '.', legal_balls_at_fall % 6)`).
- **`v_season_standings`:** Dynamically computes the Points Table and Net Run Rate per season from `matches` (`stage = 'league'`) + `team_match_statistics`.

---

## 5. Reference PostgreSQL `CREATE TABLE` Statements

> [!NOTE]
> These statements will be translated into our initial Alembic migration after your approval. All constraints are enforced directly by PostgreSQL.

```sql
-- 1. Roles & Users
CREATE TABLE roles (
    role_id     SMALLSERIAL PRIMARY KEY,
    name        VARCHAR(32) NOT NULL UNIQUE CHECK (name IN ('admin', 'scorer')),
    description TEXT
);

CREATE TABLE users (
    user_id       SERIAL PRIMARY KEY,
    role_id       SMALLINT NOT NULL REFERENCES roles(role_id) ON DELETE RESTRICT,
    username      VARCHAR(50) NOT NULL UNIQUE CHECK (char_length(username) >= 3),
    email         VARCHAR(255) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    full_name     VARCHAR(120) NOT NULL,
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    last_login_at TIMESTAMPTZ
);
CREATE INDEX idx_users_role_id ON users(role_id);

-- 2. Provenance & ETL
CREATE TABLE data_sources (
    data_source_id SMALLSERIAL PRIMARY KEY,
    code           VARCHAR(50) NOT NULL UNIQUE,
    name           VARCHAR(150) NOT NULL,
    source_type    VARCHAR(30) NOT NULL CHECK (source_type IN ('live_platform', 'cricsheet', 'kaggle', 'huggingface', 'github', 'official_manual')),
    source_url     TEXT,
    trust_level    VARCHAR(20) NOT NULL CHECK (trust_level IN ('verified', 'provisional', 'unverified')),
    notes          TEXT,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE import_runs (
    import_run_id     SERIAL PRIMARY KEY,
    data_source_id    SMALLINT NOT NULL REFERENCES data_sources(data_source_id),
    started_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at      TIMESTAMPTZ,
    status            VARCHAR(25) NOT NULL CHECK (status IN ('running', 'completed', 'completed_with_errors', 'failed')),
    records_processed INT NOT NULL DEFAULT 0 CHECK (records_processed >= 0),
    records_imported  INT NOT NULL DEFAULT 0 CHECK (records_imported >= 0),
    records_skipped   INT NOT NULL DEFAULT 0 CHECK (records_skipped >= 0),
    error_count       INT NOT NULL DEFAULT 0 CHECK (error_count >= 0),
    report_path       TEXT,
    initiated_by      INT REFERENCES users(user_id) ON DELETE SET NULL
);

-- 3. Core Tournament Entities
CREATE TABLE venues (
    venue_id   SERIAL PRIMARY KEY,
    name       VARCHAR(150) NOT NULL,
    city       VARCHAR(100) NOT NULL,
    country    VARCHAR(80) NOT NULL DEFAULT 'Nepal',
    capacity   INT CHECK (capacity IS NULL OR capacity > 0),
    pitch_type VARCHAR(50),
    timezone   VARCHAR(64) NOT NULL DEFAULT 'Asia/Kathmandu',
    UNIQUE (name, city)
);

CREATE TABLE teams (
    team_id         SERIAL PRIMARY KEY,
    name            VARCHAR(100) NOT NULL UNIQUE,
    short_name      VARCHAR(10) NOT NULL UNIQUE,
    city            VARCHAR(100) NOT NULL,
    logo_url        TEXT,
    primary_color   VARCHAR(7) CHECK (primary_color IS NULL OR primary_color ~ '^#[0-9A-Fa-f]{6}$'),
    secondary_color VARCHAR(7) CHECK (secondary_color IS NULL OR secondary_color ~ '^#[0-9A-Fa-f]{6}$'),
    description     TEXT,
    founded_year    SMALLINT,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE seasons (
    season_id            SERIAL PRIMARY KEY,
    name                 VARCHAR(100) NOT NULL UNIQUE,
    year                 SMALLINT NOT NULL UNIQUE,
    start_date           DATE NOT NULL,
    end_date             DATE NOT NULL,
    default_overs        SMALLINT NOT NULL DEFAULT 20 CHECK (default_overs BETWEEN 1 AND 50),
    points_for_win       SMALLINT NOT NULL DEFAULT 2,
    points_for_tie       SMALLINT NOT NULL DEFAULT 1,
    points_for_no_result SMALLINT NOT NULL DEFAULT 1,
    status               VARCHAR(20) NOT NULL DEFAULT 'upcoming' CHECK (status IN ('upcoming', 'ongoing', 'completed')),
    champion_team_id     INT REFERENCES teams(team_id) ON DELETE SET NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CHECK (end_date >= start_date)
);

CREATE TABLE players (
    player_id     SERIAL PRIMARY KEY,
    full_name     VARCHAR(120) NOT NULL,
    short_name    VARCHAR(60),
    date_of_birth DATE,
    nationality   VARCHAR(80) NOT NULL,
    playing_role  VARCHAR(30) NOT NULL CHECK (playing_role IN ('batter', 'bowler', 'all_rounder', 'wicketkeeper_batter')),
    batting_style VARCHAR(20) CHECK (batting_style IS NULL OR batting_style IN ('right_hand', 'left_hand')),
    bowling_style VARCHAR(40),
    photo_url     TEXT,
    cricsheet_id  VARCHAR(32) UNIQUE,
    bio           TEXT,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_players_name_lower ON players (LOWER(full_name));

CREATE TABLE season_teams (
    season_team_id      SERIAL PRIMARY KEY,
    season_id           INT NOT NULL REFERENCES seasons(season_id) ON DELETE CASCADE,
    team_id             INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    season_display_name VARCHAR(100) NOT NULL,
    captain_player_id   INT REFERENCES players(player_id) ON DELETE SET NULL,
    head_coach          VARCHAR(100),
    home_venue_id       INT REFERENCES venues(venue_id) ON DELETE SET NULL,
    UNIQUE (season_id, team_id)
);

CREATE TABLE team_squads (
    squad_id           SERIAL PRIMARY KEY,
    season_team_id     INT NOT NULL REFERENCES season_teams(season_team_id) ON DELETE CASCADE,
    player_id          INT NOT NULL REFERENCES players(player_id) ON DELETE RESTRICT,
    jersey_number      SMALLINT CHECK (jersey_number IS NULL OR jersey_number BETWEEN 0 AND 999),
    acquisition_type   VARCHAR(25) DEFAULT 'auction' CHECK (acquisition_type IN ('marquee', 'retained', 'auction', 'overseas', 'replacement', 'draft')),
    is_overseas        BOOLEAN NOT NULL DEFAULT FALSE,
    is_active_in_squad BOOLEAN NOT NULL DEFAULT TRUE,
    joined_date        DATE,
    left_date          DATE,
    UNIQUE (season_team_id, player_id),
    CHECK (left_date IS NULL OR joined_date IS NULL OR left_date >= joined_date)
);
CREATE INDEX idx_team_squads_player ON team_squads(player_id);

-- 4. Matches, Officials, Scorers & Playing XI
CREATE TABLE matches (
    match_id            SERIAL PRIMARY KEY,
    season_id           INT NOT NULL REFERENCES seasons(season_id) ON DELETE RESTRICT,
    match_number        SMALLINT NOT NULL,
    stage               VARCHAR(20) NOT NULL DEFAULT 'league' CHECK (stage IN ('league', 'qualifier_1', 'eliminator', 'qualifier_2', 'final', 'warm_up')),
    venue_id            INT NOT NULL REFERENCES venues(venue_id) ON DELETE RESTRICT,
    team1_id            INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    team2_id            INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    scheduled_start_utc TIMESTAMPTZ NOT NULL,
    scheduled_overs     SMALLINT NOT NULL DEFAULT 20 CHECK (scheduled_overs BETWEEN 1 AND 50),
    status              VARCHAR(20) NOT NULL DEFAULT 'scheduled' CHECK (status IN ('scheduled', 'toss', 'live', 'innings_break', 'completed', 'no_result', 'abandoned')),
    toss_winner_team_id INT REFERENCES teams(team_id),
    toss_decision       VARCHAR(10) CHECK (toss_decision IS NULL OR toss_decision IN ('bat', 'bowl')),
    result_type         VARCHAR(20) CHECK (result_type IS NULL OR result_type IN ('normal', 'dls', 'super_over', 'tie', 'no_result', 'abandoned')),
    winner_team_id      INT REFERENCES teams(team_id),
    win_margin_runs     SMALLINT CHECK (win_margin_runs IS NULL OR win_margin_runs > 0),
    win_margin_wickets  SMALLINT CHECK (win_margin_wickets IS NULL OR win_margin_wickets BETWEEN 1 AND 10),
    player_of_match_id  INT REFERENCES players(player_id),
    result_summary      VARCHAR(255),
    data_source_id      SMALLINT NOT NULL REFERENCES data_sources(data_source_id),
    external_match_id   VARCHAR(100),
    provenance_status   VARCHAR(20) NOT NULL DEFAULT 'verified' CHECK (provenance_status IN ('verified', 'provisional', 'unverified')),
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (season_id, match_number),
    UNIQUE (data_source_id, external_match_id),
    CHECK (team1_id <> team2_id),
    CHECK (toss_winner_team_id IS NULL OR toss_winner_team_id IN (team1_id, team2_id)),
    CHECK (winner_team_id IS NULL OR winner_team_id IN (team1_id, team2_id)),
    CHECK (NOT (win_margin_runs IS NOT NULL AND win_margin_wickets IS NOT NULL))
);
CREATE INDEX idx_matches_season_status ON matches(season_id, status);
CREATE INDEX idx_matches_scheduled ON matches(scheduled_start_utc DESC);

CREATE TABLE officials (
    official_id  SERIAL PRIMARY KEY,
    full_name    VARCHAR(120) NOT NULL,
    nationality  VARCHAR(80),
    cricsheet_id VARCHAR(32) UNIQUE
);

CREATE TABLE match_officials (
    match_official_id SERIAL PRIMARY KEY,
    match_id          INT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    official_id       INT NOT NULL REFERENCES officials(official_id) ON DELETE RESTRICT,
    role              VARCHAR(30) NOT NULL CHECK (role IN ('on_field_umpire', 'third_umpire', 'match_referee', 'reserve_umpire')),
    UNIQUE (match_id, official_id, role)
);

CREATE TABLE match_scorers (
    match_scorer_id SERIAL PRIMARY KEY,
    match_id        INT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    user_id         INT NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    assigned_by     INT REFERENCES users(user_id) ON DELETE SET NULL,
    assigned_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, user_id)
);
CREATE INDEX idx_match_scorers_user ON match_scorers(user_id);

CREATE TABLE match_players (
    match_player_id    SERIAL PRIMARY KEY,
    match_id           INT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    team_id            INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    player_id          INT NOT NULL REFERENCES players(player_id) ON DELETE RESTRICT,
    is_playing_xi      BOOLEAN NOT NULL DEFAULT TRUE,
    is_captain         BOOLEAN NOT NULL DEFAULT FALSE,
    is_wicketkeeper    BOOLEAN NOT NULL DEFAULT FALSE,
    batting_position   SMALLINT CHECK (batting_position IS NULL OR batting_position BETWEEN 1 AND 12),
    is_substitute      BOOLEAN NOT NULL DEFAULT FALSE,
    replaced_player_id INT REFERENCES players(player_id),
    UNIQUE (match_id, player_id)
);
CREATE INDEX idx_match_players_match_team ON match_players(match_id, team_id);

-- 5. Innings & Ball-by-Ball Scoring Ledger
CREATE TABLE innings (
    innings_id             SERIAL PRIMARY KEY,
    match_id               INT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    innings_number         SMALLINT NOT NULL CHECK (innings_number >= 1),
    is_super_over          BOOLEAN NOT NULL DEFAULT FALSE,
    batting_team_id        INT NOT NULL REFERENCES teams(team_id),
    bowling_team_id        INT NOT NULL REFERENCES teams(team_id),
    max_legal_balls        SMALLINT NOT NULL DEFAULT 120 CHECK (max_legal_balls BETWEEN 6 AND 300),
    target_runs            SMALLINT CHECK (target_runs IS NULL OR target_runs > 0),
    is_dls_revised         BOOLEAN NOT NULL DEFAULT FALSE,
    dls_par_score          SMALLINT,
    status                 VARCHAR(20) NOT NULL DEFAULT 'not_started' CHECK (status IN ('not_started', 'in_progress', 'completed', 'abandoned')),
    completion_reason      VARCHAR(25) CHECK (completion_reason IS NULL OR completion_reason IN ('all_out', 'overs_completed', 'target_chased', 'abandoned', 'forfeited')),
    total_runs             SMALLINT NOT NULL DEFAULT 0 CHECK (total_runs >= 0),
    total_wickets          SMALLINT NOT NULL DEFAULT 0 CHECK (total_wickets BETWEEN 0 AND 10),
    legal_balls_bowled     SMALLINT NOT NULL DEFAULT 0 CHECK (legal_balls_bowled >= 0),
    current_striker_id     INT REFERENCES players(player_id),
    current_non_striker_id INT REFERENCES players(player_id),
    current_bowler_id      INT REFERENCES players(player_id),
    state_version          INT NOT NULL DEFAULT 0,
    started_at             TIMESTAMPTZ,
    ended_at               TIMESTAMPTZ,
    UNIQUE (match_id, innings_number),
    CHECK (batting_team_id <> bowling_team_id)
);
CREATE UNIQUE INDEX uq_single_live_innings ON innings(match_id) WHERE status = 'in_progress';
CREATE INDEX idx_innings_match ON innings(match_id);

CREATE TABLE deliveries (
    delivery_id          BIGSERIAL PRIMARY KEY,
    innings_id           INT NOT NULL REFERENCES innings(innings_id) ON DELETE CASCADE,
    innings_sequence     INT NOT NULL CHECK (innings_sequence >= 1),
    event_type           VARCHAR(15) NOT NULL DEFAULT 'delivery' CHECK (event_type IN ('delivery', 'penalty')),
    over_number          SMALLINT NOT NULL CHECK (over_number >= 1),
    ball_in_over         SMALLINT NOT NULL CHECK (ball_in_over >= 1),
    legal_ball_in_over   SMALLINT CHECK (legal_ball_in_over IS NULL OR legal_ball_in_over BETWEEN 1 AND 6),
    striker_id           INT NOT NULL REFERENCES players(player_id),
    non_striker_id       INT NOT NULL REFERENCES players(player_id),
    bowler_id            INT NOT NULL REFERENCES players(player_id),
    batter_runs          SMALLINT NOT NULL DEFAULT 0 CHECK (batter_runs >= 0),
    extra_runs           SMALLINT NOT NULL DEFAULT 0 CHECK (extra_runs >= 0),
    total_runs           SMALLINT NOT NULL DEFAULT 0 CHECK (total_runs = batter_runs + extra_runs),
    bowler_conceded_runs SMALLINT NOT NULL DEFAULT 0 CHECK (bowler_conceded_runs BETWEEN 0 AND total_runs),
    is_legal_delivery    BOOLEAN NOT NULL DEFAULT TRUE,
    counts_as_ball_faced BOOLEAN NOT NULL DEFAULT TRUE,
    is_boundary_four     BOOLEAN NOT NULL DEFAULT FALSE,
    is_boundary_six      BOOLEAN NOT NULL DEFAULT FALSE,
    commentary           TEXT,
    idempotency_key      VARCHAR(64),
    is_active            BOOLEAN NOT NULL DEFAULT TRUE,
    recorded_by          INT REFERENCES users(user_id),
    recorded_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    voided_by            INT REFERENCES users(user_id),
    voided_at            TIMESTAMPTZ,
    void_reason          TEXT,
    CHECK (striker_id <> non_striker_id),
    CHECK ((is_legal_delivery = TRUE AND legal_ball_in_over IS NOT NULL) OR (is_legal_delivery = FALSE AND legal_ball_in_over IS NULL)),
    CHECK (NOT (is_boundary_four AND is_boundary_six))
);
CREATE UNIQUE INDEX uq_deliveries_active_seq ON deliveries(innings_id, innings_sequence) WHERE is_active = TRUE;
CREATE UNIQUE INDEX uq_deliveries_active_over_ball ON deliveries(innings_id, over_number, ball_in_over) WHERE is_active = TRUE;
CREATE UNIQUE INDEX uq_deliveries_idempotency ON deliveries(innings_id, idempotency_key) WHERE idempotency_key IS NOT NULL;
CREATE INDEX idx_deliveries_striker ON deliveries(striker_id) WHERE is_active = TRUE;
CREATE INDEX idx_deliveries_bowler ON deliveries(bowler_id) WHERE is_active = TRUE;

CREATE TABLE delivery_extras (
    delivery_extra_id BIGSERIAL PRIMARY KEY,
    delivery_id       BIGINT NOT NULL REFERENCES deliveries(delivery_id) ON DELETE CASCADE,
    extra_type        VARCHAR(15) NOT NULL CHECK (extra_type IN ('wide', 'no_ball', 'bye', 'leg_bye', 'penalty')),
    runs              SMALLINT NOT NULL CHECK (runs > 0),
    charged_to_bowler BOOLEAN NOT NULL,
    UNIQUE (delivery_id, extra_type),
    CHECK (
        (extra_type IN ('wide', 'no_ball') AND charged_to_bowler = TRUE)
        OR (extra_type IN ('bye', 'leg_bye', 'penalty') AND charged_to_bowler = FALSE)
    )
);
CREATE INDEX idx_delivery_extras_delivery ON delivery_extras(delivery_id);

CREATE TABLE wickets (
    wicket_id             BIGSERIAL PRIMARY KEY,
    delivery_id           BIGINT NOT NULL REFERENCES deliveries(delivery_id) ON DELETE CASCADE,
    innings_id            INT NOT NULL REFERENCES innings(innings_id) ON DELETE CASCADE,
    wicket_number         SMALLINT CHECK (wicket_number IS NULL OR wicket_number BETWEEN 1 AND 10),
    dismissed_player_id   INT NOT NULL REFERENCES players(player_id),
    dismissal_type        VARCHAR(30) NOT NULL CHECK (dismissal_type IN (
        'bowled', 'caught', 'caught_and_bowled', 'lbw', 'run_out', 'stumped',
        'hit_wicket', 'retired_out', 'retired_hurt', 'obstructing_the_field',
        'hit_the_ball_twice', 'timed_out'
    )),
    bowler_id             INT REFERENCES players(player_id),
    fielder1_player_id    INT REFERENCES players(player_id),
    fielder2_player_id    INT REFERENCES players(player_id),
    credited_to_bowler    BOOLEAN NOT NULL,
    counts_as_team_wicket BOOLEAN NOT NULL DEFAULT TRUE,
    team_score_at_fall    SMALLINT NOT NULL CHECK (team_score_at_fall >= 0),
    legal_balls_at_fall   SMALLINT NOT NULL CHECK (legal_balls_at_fall >= 0),
    is_active             BOOLEAN NOT NULL DEFAULT TRUE,
    CHECK (NOT (dismissal_type = 'retired_hurt' AND (counts_as_team_wicket = TRUE OR credited_to_bowler = TRUE))),
    CHECK (NOT (dismissal_type IN ('run_out', 'retired_out', 'retired_hurt', 'obstructing_the_field', 'hit_the_ball_twice', 'timed_out') AND credited_to_bowler = TRUE))
);
CREATE UNIQUE INDEX uq_active_wicket_num ON wickets(innings_id, wicket_number) WHERE is_active = TRUE AND counts_as_team_wicket = TRUE;
CREATE INDEX idx_wickets_bowler ON wickets(bowler_id) WHERE is_active = TRUE AND credited_to_bowler = TRUE;

CREATE TABLE delivery_audit_logs (
    audit_id       BIGSERIAL PRIMARY KEY,
    delivery_id    BIGINT NOT NULL REFERENCES deliveries(delivery_id) ON DELETE CASCADE,
    innings_id     INT NOT NULL REFERENCES innings(innings_id) ON DELETE CASCADE,
    action         VARCHAR(15) NOT NULL CHECK (action IN ('create', 'correct', 'void')),
    previous_state JSONB,
    new_state      JSONB,
    reason         TEXT,
    performed_by   INT NOT NULL REFERENCES users(user_id),
    performed_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_audit_innings_time ON delivery_audit_logs(innings_id, performed_at DESC);

-- 6. Derived Statistics & Announcements
CREATE TABLE player_match_statistics (
    stat_id          BIGSERIAL PRIMARY KEY,
    match_id         INT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    player_id        INT NOT NULL REFERENCES players(player_id) ON DELETE RESTRICT,
    team_id          INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    is_super_over    BOOLEAN NOT NULL DEFAULT FALSE,
    runs_scored      SMALLINT NOT NULL DEFAULT 0,
    balls_faced      SMALLINT NOT NULL DEFAULT 0,
    fours            SMALLINT NOT NULL DEFAULT 0,
    sixes            SMALLINT NOT NULL DEFAULT 0,
    is_dismissed     BOOLEAN NOT NULL DEFAULT FALSE,
    balls_bowled     SMALLINT NOT NULL DEFAULT 0,
    maidens          SMALLINT NOT NULL DEFAULT 0,
    runs_conceded    SMALLINT NOT NULL DEFAULT 0,
    wickets_taken    SMALLINT NOT NULL DEFAULT 0,
    wides_bowled     SMALLINT NOT NULL DEFAULT 0,
    noballs_bowled   SMALLINT NOT NULL DEFAULT 0,
    catches          SMALLINT NOT NULL DEFAULT 0,
    stumpings        SMALLINT NOT NULL DEFAULT 0,
    run_outs         SMALLINT NOT NULL DEFAULT 0,
    recomputed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, player_id, is_super_over)
);
CREATE INDEX idx_pms_player ON player_match_statistics(player_id) WHERE is_super_over = FALSE;

CREATE TABLE team_match_statistics (
    team_stat_id      BIGSERIAL PRIMARY KEY,
    match_id          INT NOT NULL REFERENCES matches(match_id) ON DELETE CASCADE,
    team_id           INT NOT NULL REFERENCES teams(team_id) ON DELETE RESTRICT,
    runs_scored       SMALLINT NOT NULL DEFAULT 0,
    wickets_lost      SMALLINT NOT NULL DEFAULT 0,
    legal_balls_faced SMALLINT NOT NULL DEFAULT 0,
    is_all_out        BOOLEAN NOT NULL DEFAULT FALSE,
    nrr_runs_scored   SMALLINT NOT NULL DEFAULT 0,
    nrr_balls_faced   SMALLINT NOT NULL DEFAULT 0,
    nrr_runs_conceded SMALLINT NOT NULL DEFAULT 0,
    nrr_balls_bowled  SMALLINT NOT NULL DEFAULT 0,
    fours             SMALLINT NOT NULL DEFAULT 0,
    sixes             SMALLINT NOT NULL DEFAULT 0,
    extras_conceded   SMALLINT NOT NULL DEFAULT 0,
    recomputed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (match_id, team_id)
);
CREATE INDEX idx_tms_team ON team_match_statistics(team_id);

CREATE TABLE announcements (
    announcement_id SERIAL PRIMARY KEY,
    season_id       INT REFERENCES seasons(season_id) ON DELETE SET NULL,
    title           VARCHAR(200) NOT NULL,
    slug            VARCHAR(220) NOT NULL UNIQUE,
    category        VARCHAR(25) NOT NULL DEFAULT 'announcement' CHECK (category IN ('news', 'announcement', 'match_report', 'schedule_update')),
    summary         TEXT,
    content         TEXT NOT NULL,
    cover_image_url TEXT,
    is_published    BOOLEAN NOT NULL DEFAULT FALSE,
    published_at    TIMESTAMPTZ,
    author_id       INT NOT NULL REFERENCES users(user_id),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_announcements_pub ON announcements(is_published, published_at DESC);

-- 7. Logical View: Fall of Wickets
CREATE VIEW v_fall_of_wickets AS
SELECT
    w.innings_id,
    w.wicket_number,
    w.dismissed_player_id,
    p.full_name AS dismissed_player_name,
    w.dismissal_type,
    w.team_score_at_fall,
    w.legal_balls_at_fall,
    CONCAT(w.legal_balls_at_fall / 6, '.', w.legal_balls_at_fall % 6) AS overs_at_fall,
    w.delivery_id
FROM wickets w
JOIN players p ON p.player_id = w.dismissed_player_id
WHERE w.is_active = TRUE
  AND w.counts_as_team_wicket = TRUE
ORDER BY w.innings_id, w.wicket_number;
```

---

## 6. Sample Seed `INSERT` Statements (Structural Reference)

> [!NOTE]
> The seed records below are **structural configuration records** (roles, sources, real NPL franchise names, and the TU Ground venue). Historical match results and player stats will **only** be populated by our verified ETL pipeline or live scorer console — never fabricated.

```sql
INSERT INTO roles (name, description) VALUES
('admin', 'Full tournament, squad, user, and match administration'),
('scorer', 'Live ball-by-ball scoring for assigned matches');

INSERT INTO data_sources (code, name, source_type, trust_level) VALUES
('npl_live', 'NPL Digital Live Scoring Engine', 'live_platform', 'verified'),
('cricsheet_npl', 'Cricsheet NPL Ball-by-Ball Archive', 'cricsheet', 'verified');

INSERT INTO venues (name, city, country, capacity, timezone) VALUES
('Tribhuvan University International Cricket Ground', 'Kirtipur, Kathmandu', 'Nepal', 15000, 'Asia/Kathmandu');

INSERT INTO teams (name, short_name, city, primary_color, secondary_color) VALUES
('Biratnagar Kings',    'BK',  'Biratnagar',    '#0A2240', '#F59E0B'),
('Chitwan Rhinos',      'CR',  'Bharatpur',     '#1B365D', '#EA580C'),
('Janakpur Bolts',      'JB',  'Janakpur',      '#3B0764', '#EC4899'),
('Kathmandu Gurkhas',   'KG',  'Kathmandu',     '#1E3A8A', '#DC2626'),
('Karnali Yaks',        'KY',  'Birendranagar', '#111827', '#D97706'),
('Lumbini Lions',       'LL',  'Siddharthanagar','#7F1D1D', '#FACC15'),
('Pokhara Avengers',    'PA',  'Pokhara',       '#0F172A', '#38BDF8'),
('Sudurpaschim Royals', 'SR',  'Dhangadhi',     '#064E3B', '#FBBF24');
```

---

## 7. Core Analytical & Cricket SQL Queries

These production-grade PostgreSQL queries demonstrate genuine DBMS mastery (CTEs, window functions, conditional aggregation, and cricket-accurate arithmetic).

### Query 1: Automated Batting Scorecard for an Innings
```sql
WITH batter_agg AS (
    SELECT
        d.striker_id AS player_id,
        MIN(d.innings_sequence) AS first_ball_seq,
        SUM(d.batter_runs) AS runs,
        SUM(CASE WHEN d.counts_as_ball_faced THEN 1 ELSE 0 END) AS balls_faced,
        SUM(CASE WHEN d.is_boundary_four THEN 1 ELSE 0 END) AS fours,
        SUM(CASE WHEN d.is_boundary_six THEN 1 ELSE 0 END) AS sixes
    FROM deliveries d
    WHERE d.innings_id = :innings_id
      AND d.is_active = TRUE
      AND d.event_type = 'delivery'
    GROUP BY d.striker_id
)
SELECT
    p.player_id,
    p.full_name,
    b.runs,
    b.balls_faced,
    b.fours,
    b.sixes,
    CASE WHEN b.balls_faced > 0
         THEN ROUND((b.runs::NUMERIC * 100.0) / b.balls_faced, 2)
         ELSE 0.00
    END AS strike_rate,
    COALESCE(w.dismissal_type, 'not_out') AS dismissal_status,
    bowler.full_name AS dismissed_by_bowler,
    f1.full_name AS fielder_name
FROM batter_agg b
JOIN players p ON p.player_id = b.player_id
LEFT JOIN wickets w
       ON w.innings_id = :innings_id
      AND w.dismissed_player_id = b.player_id
      AND w.is_active = TRUE
      AND w.counts_as_team_wicket = TRUE
LEFT JOIN players bowler ON bowler.player_id = w.bowler_id
LEFT JOIN players f1 ON f1.player_id = w.fielder1_player_id
ORDER BY b.first_ball_seq;
```

### Query 2: Automated Bowling Figures (Including Maiden Overs)
```sql
WITH over_summary AS (
    SELECT
        d.bowler_id,
        d.over_number,
        SUM(CASE WHEN d.is_legal_delivery THEN 1 ELSE 0 END) AS legal_balls,
        SUM(d.bowler_conceded_runs) AS runs_in_over
    FROM deliveries d
    WHERE d.innings_id = :innings_id
      AND d.is_active = TRUE
      AND d.event_type = 'delivery'
    GROUP BY d.bowler_id, d.over_number
),
bowler_wickets AS (
    SELECT
        w.bowler_id,
        COUNT(*) AS wickets
    FROM wickets w
    WHERE w.innings_id = :innings_id
      AND w.is_active = TRUE
      AND w.credited_to_bowler = TRUE
    GROUP BY w.bowler_id
)
SELECT
    p.player_id,
    p.full_name,
    SUM(o.legal_balls) AS legal_balls,
    CONCAT(SUM(o.legal_balls) / 6, '.', SUM(o.legal_balls) % 6) AS overs_display,
    SUM(CASE WHEN o.legal_balls = 6 AND o.runs_in_over = 0 THEN 1 ELSE 0 END) AS maidens,
    SUM(o.runs_in_over) AS runs_conceded,
    COALESCE(bw.wickets, 0) AS wickets,
    CASE WHEN SUM(o.legal_balls) > 0
         THEN ROUND((SUM(o.runs_in_over)::NUMERIC * 6.0) / SUM(o.legal_balls), 2)
         ELSE 0.00
    END AS economy_rate
FROM over_summary o
JOIN players p ON p.player_id = o.bowler_id
LEFT JOIN bowler_wickets bw ON bw.bowler_id = o.bowler_id
GROUP BY p.player_id, p.full_name, bw.wickets
ORDER BY wickets DESC, economy_rate ASC;
```

### Query 3: Points Table & Official Net Run Rate (League Stage Only)
```sql
WITH league_matches AS (
    SELECT m.*, s.points_for_win, s.points_for_tie, s.points_for_no_result
    FROM matches m
    JOIN seasons s ON s.season_id = m.season_id
    WHERE m.season_id = :season_id
      AND m.stage = 'league'
      AND m.status IN ('completed', 'no_result', 'abandoned')
),
team_results AS (
    SELECT
        st.team_id,
        COUNT(lm.match_id) AS played,
        SUM(CASE WHEN lm.winner_team_id = st.team_id THEN 1 ELSE 0 END) AS wins,
        SUM(CASE WHEN lm.winner_team_id IS NOT NULL AND lm.winner_team_id <> st.team_id THEN 1 ELSE 0 END) AS losses,
        SUM(CASE WHEN lm.result_type IN ('no_result', 'abandoned') THEN 1 ELSE 0 END) AS no_results,
        SUM(CASE
            WHEN lm.winner_team_id = st.team_id THEN lm.points_for_win
            WHEN lm.result_type = 'tie' THEN lm.points_for_tie
            WHEN lm.result_type IN ('no_result', 'abandoned') THEN lm.points_for_no_result
            ELSE 0
        END) AS points,
        COALESCE(SUM(CASE WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_runs_scored ELSE 0 END), 0) AS for_runs,
        COALESCE(SUM(CASE WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_balls_faced ELSE 0 END), 0) AS for_balls,
        COALESCE(SUM(CASE WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_runs_conceded ELSE 0 END), 0) AS against_runs,
        COALESCE(SUM(CASE WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_balls_bowled ELSE 0 END), 0) AS against_balls
    FROM season_teams st
    LEFT JOIN league_matches lm
           ON lm.team1_id = st.team_id OR lm.team2_id = st.team_id
    LEFT JOIN team_match_statistics tms
           ON tms.match_id = lm.match_id AND tms.team_id = st.team_id
    WHERE st.season_id = :season_id
    GROUP BY st.team_id
)
SELECT
    ROW_NUMBER() OVER (
        ORDER BY
            tr.points DESC,
            tr.wins DESC,
            (
                CASE WHEN tr.for_balls > 0 THEN (tr.for_runs::NUMERIC * 6.0 / tr.for_balls) ELSE 0 END
                - CASE WHEN tr.against_balls > 0 THEN (tr.against_runs::NUMERIC * 6.0 / tr.against_balls) ELSE 0 END
            ) DESC
    ) AS position,
    t.team_id,
    t.name,
    t.short_name,
    tr.played,
    tr.wins,
    tr.losses,
    tr.no_results,
    tr.points,
    ROUND(
        (CASE WHEN tr.for_balls > 0 THEN (tr.for_runs::NUMERIC * 6.0 / tr.for_balls) ELSE 0 END)
        - (CASE WHEN tr.against_balls > 0 THEN (tr.against_runs::NUMERIC * 6.0 / tr.against_balls) ELSE 0 END),
        3
    ) AS net_run_rate
FROM team_results tr
JOIN teams t ON t.team_id = tr.team_id
ORDER BY position;
```

### Query 4: Worm Graph & Manhattan (Runs per Over) Chart Data
```sql
SELECT
    i.innings_number,
    t.short_name AS batting_team,
    d.over_number,
    SUM(d.total_runs) AS runs_in_over,
    SUM(SUM(d.total_runs)) OVER (
        PARTITION BY i.innings_id
        ORDER BY d.over_number
    ) AS cumulative_runs,
    COUNT(w.wicket_id) FILTER (WHERE w.counts_as_team_wicket = TRUE) AS wickets_in_over
FROM innings i
JOIN teams t ON t.team_id = i.batting_team_id
JOIN deliveries d ON d.innings_id = i.innings_id AND d.is_active = TRUE
LEFT JOIN wickets w ON w.delivery_id = d.delivery_id AND w.is_active = TRUE
WHERE i.match_id = :match_id
  AND i.is_super_over = FALSE
GROUP BY i.innings_id, i.innings_number, t.short_name, d.over_number
ORDER BY i.innings_number, d.over_number;
```
