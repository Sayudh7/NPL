# NPL Digital — REST API & WebSocket Specification (Step 5)

This contract lets **Member 1 (Frontend)** and **Member 2 (Backend)** build in parallel with zero ambiguity. All REST routes are versioned under `/api/v1` and auto-documented via FastAPI OpenAPI/Swagger (`/docs`).

---

## 1. Global API Conventions

### Authentication & Authorization
- **Public Read Routes:** No token required.
- **Protected Routes (`/api/v1/admin/*`, `/api/v1/scorer/*`):** Require `Authorization: Bearer <access_token>`.
- **RBAC Rules:**
  - `admin`: Full access to `/admin/*` and `/scorer/*`.
  - `scorer`: Access **only** to `/scorer/*` routes for matches where `(match_id, current_user.user_id)` exists in `match_scorers`.

### Pagination & Filtering
List endpoints accept `?page=1&page_size=20` (max `100`) and return:
```json
{
  "items": [],
  "meta": {
    "page": 1,
    "page_size": 20,
    "total_items": 64,
    "total_pages": 4
  }
}
```

### Standard Error Response Envelope
Every `4xx` / `5xx` error returns a consistent structure for clean React error handling:
```json
{
  "error": {
    "code": "INVALID_DELIVERY_STATE",
    "message": "Bowler cannot bowl two consecutive overs in the same innings.",
    "details": {
      "bowler_id": 14,
      "previous_over_bowler_id": 14
    }
  }
}
```

### Idempotency for Live Scoring
`POST /api/v1/scorer/matches/{match_id}/deliveries` accepts an `Idempotency-Key: <uuid>` header. If a flaky Wi-Fi connection retries the same ball submission, FastAPI returns the original `200`/`201` response instead of duplicating the delivery.

---

## 2. Public Read Endpoints

| Method | Endpoint | Query Parameters | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/v1/health` | — | API & PostgreSQL connectivity health check |
| `GET` | `/api/v1/home` | `season_id` (optional, defaults to latest) | Aggregated homepage payload: featured live match, upcoming/recent matches, top-4 standings preview, stat leaders, latest announcements |
| `GET` | `/api/v1/seasons` | `status` | List all NPL seasons |
| `GET` | `/api/v1/seasons/{season_id}` | — | Season detail + champion + participating teams |
| `GET` | `/api/v1/teams` | `season_id` | List participating teams with season stats preview |
| `GET` | `/api/v1/teams/{team_id}` | `season_id` | Team profile, captain, squad roster, W/L record, current table position |
| `GET` | `/api/v1/players` | `season_id`, `team_id`, `role`, `search`, `page`, `page_size` | Filterable player directory |
| `GET` | `/api/v1/players/{player_id}` | `season_id` (optional = career) | Player profile + DB-calculated batting/bowling career & season-by-season stats |
| `GET` | `/api/v1/matches` | `season_id`, `status` (`live`/`upcoming`/`completed`), `team_id`, `stage`, `page`, `page_size` | Match Centre listing |
| `GET` | `/api/v1/matches/{match_id}` | — | Full match metadata, venue, toss, Playing XI, officials, provenance badge |
| `GET` | `/api/v1/matches/{match_id}/scorecard` | — | Live or completed multi-innings scorecard: score summary, striker/non-striker/bowler, last 6 balls, partnership, batting & bowling tables, extras breakdown, Fall of Wickets |
| `GET` | `/api/v1/matches/{match_id}/commentary` | `innings_number`, `over_number`, `limit`, `before_seq` | Reverse-chronological ball-by-ball commentary feed |
| `GET` | `/api/v1/matches/{match_id}/charts` | — | Chart.js-ready Manhattan (runs/over), Worm (cumulative runs + wicket markers), and run-type breakdown |
| `GET` | `/api/v1/standings` | `season_id` | Dynamically calculated Points Table + official NRR + last-5 form |
| `GET` | `/api/v1/statistics/batting` | `season_id`, `metric` (`most_runs`/`highest_score`/`best_average`/`best_strike_rate`/`most_fours`/`most_sixes`/`most_fifties`/`most_hundreds`), `min_innings`, `limit` | Batting leaderboards |
| `GET` | `/api/v1/statistics/bowling` | `season_id`, `metric` (`most_wickets`/`best_figures`/`best_average`/`best_economy`/`best_strike_rate`/`most_maidens`), `min_overs`, `limit` | Bowling leaderboards |
| `GET` | `/api/v1/statistics/teams` | `season_id` | Highest/lowest team totals, win percentages |
| `GET` | `/api/v1/statistics/head-to-head` | `team1_id`, `team2_id`, `season_id` | Head-to-head match history & aggregate record |
| `GET` | `/api/v1/announcements` | `season_id`, `category`, `page`, `page_size` | Published tournament news & announcements |

---

## 3. Authentication Endpoints

| Method | Endpoint | Access | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/login` | Public | Validates credentials, returns JWT `access_token`, `token_type`, and user profile/role |
| `GET` | `/api/v1/auth/me` | Authenticated | Returns current authenticated user details & permissions |
| `POST` | `/api/v1/auth/change-password` | Authenticated | Allows logged-in admin/scorer to rotate their password |

---

## 4. Admin Management Endpoints (`role = admin`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/admin/dashboard/summary` | KPI summary cards (seasons, teams, players, scheduled/live/completed matches, recent import runs) |
| `POST` / `PUT` | `/api/v1/admin/seasons` / `/{season_id}` | Create or update season configuration |
| `POST` / `PUT` | `/api/v1/admin/venues` / `/{venue_id}` | Manage cricket venues |
| `POST` / `PUT` | `/api/v1/admin/teams` / `/{team_id}` | Create or update franchise teams |
| `POST` | `/api/v1/admin/seasons/{season_id}/teams` | Register a team into a season (`season_teams`) with captain/coach |
| `POST` / `PUT` | `/api/v1/admin/players` / `/{player_id}` | Create or update player profiles |
| `POST` / `DELETE` | `/api/v1/admin/season-teams/{season_team_id}/squads` | Register or deactivate players in a season squad |
| `POST` / `PUT` | `/api/v1/admin/matches` / `/{match_id}` | Schedule a match, update venue/time, or finalize match metadata |
| `PUT` | `/api/v1/admin/matches/{match_id}/playing-xi` | Set Playing XI (11 players per team, captain, wicketkeeper) |
| `POST` / `DELETE` | `/api/v1/admin/matches/{match_id}/scorers` | Assign or unassign a Scorer to a match |
| `POST` / `PUT` | `/api/v1/admin/users` / `/{user_id}` | Create/disable scorer or admin accounts |
| `POST` / `PUT` / `DELETE` | `/api/v1/admin/announcements` / `/{id}` | Publish or edit announcements |

---

## 5. Ball-by-Ball Scoring Engine Endpoints (`role = scorer (assigned) | admin`)

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/scorer/matches` | Lists matches assigned to the logged-in scorer (all matches for admin) |
| `POST` | `/api/v1/scorer/matches/{match_id}/toss` | Records toss winner and decision (`bat`/`bowl`), sets match status to `toss` |
| `POST` | `/api/v1/scorer/matches/{match_id}/innings/start` | Starts Innings 1, 2, or Super Over; sets opening striker, non-striker, opening bowler, and `max_legal_balls` |
| `POST` | `/api/v1/scorer/matches/{match_id}/deliveries` | **Core Engine:** Validates & commits a single delivery (runs, composite extras, dismissal, commentary) atomically in PostgreSQL, updates match state, and broadcasts via WebSocket |
| `PUT` | `/api/v1/scorer/matches/{match_id}/deliveries/{delivery_id}` | **Controlled Correction:** Updates a previously recorded delivery with mandatory `reason`, logs before/after JSONB to `delivery_audit_logs`, deterministically replays innings state, and broadcasts updated snapshot |
| `POST` | `/api/v1/scorer/matches/{match_id}/deliveries/{delivery_id}/void` | Voids an erroneously duplicated/last ball with audit trail and replays innings state |
| `PUT` | `/api/v1/scorer/matches/{match_id}/innings/{innings_id}/dls` | Applies official DLS revised target and revised `max_legal_balls` |
| `POST` | `/api/v1/scorer/matches/{match_id}/innings/{innings_id}/complete` | Marks innings complete (or triggers automatically on all-out / overs completed / target chased) and recomputes `player_match_statistics` & `team_match_statistics` |
| `POST` | `/api/v1/scorer/matches/{match_id}/complete` | Finalizes match result, Player of the Match, and recomputes season standings |
| `GET` | `/api/v1/scorer/matches/{match_id}/audit-logs` | Views immutable scorer correction audit history |

---

## 6. Key JSON Payload Contracts

### 6.1 `POST /api/v1/scorer/matches/{match_id}/deliveries` (Request)
Example: **No-Ball + 2 Byes + Run-Out of Non-Striker** (demonstrating composite extras & non-striker dismissal)
```json
{
  "innings_id": 42,
  "striker_id": 101,
  "non_striker_id": 102,
  "bowler_id": 205,
  "batter_runs": 0,
  "is_boundary_four": false,
  "is_boundary_six": false,
  "extras": [
    { "extra_type": "no_ball", "runs": 1 },
    { "extra_type": "bye", "runs": 2 }
  ],
  "wicket": {
    "dismissed_player_id": 102,
    "dismissal_type": "run_out",
    "fielder1_player_id": 211,
    "fielder2_player_id": 209
  },
  "next_batter_id": 103,
  "next_striker_id": 101,
  "commentary": "No-ball! Batters scramble two byes, direct hit at the non-striker's end catches the non-striker short."
}
```

### 6.2 `GET /api/v1/matches/{match_id}/scorecard` (Response Summary Shape)
```json
{
  "match_id": 15,
  "status": "live",
  "stage": "league",
  "provenance_status": "verified",
  "venue": { "venue_id": 1, "name": "TU International Cricket Ground", "city": "Kirtipur, Kathmandu" },
  "toss": { "winner_team_id": 3, "decision": "bowl" },
  "live_state": {
    "innings_id": 42,
    "innings_number": 2,
    "batting_team": { "team_id": 3, "short_name": "JB", "name": "Janakpur Bolts" },
    "bowling_team": { "team_id": 8, "short_name": "SR", "name": "Sudurpaschim Royals" },
    "score": 114,
    "wickets": 3,
    "overs": "13.4",
    "legal_balls": 82,
    "max_legal_balls": 120,
    "target": 168,
    "current_run_rate": 8.34,
    "required_run_rate": 8.53,
    "runs_needed": 54,
    "balls_remaining": 38,
    "striker": { "player_id": 101, "name": "Aasif Sheikh", "runs": 46, "balls": 31, "fours": 5, "sixes": 2, "strike_rate": 148.39 },
    "non_striker": { "player_id": 103, "name": "Anil Sah", "runs": 12, "balls": 9, "fours": 1, "sixes": 0, "strike_rate": 133.33 },
    "current_bowler": { "player_id": 205, "name": "Dipendra Singh Airee", "overs": "2.4", "maidens": 0, "runs": 19, "wickets": 1, "economy": 7.13 },
    "current_partnership": { "runs": 28, "balls": 19 },
    "recent_deliveries": ["1", "4", "0", "W", "1nb", "2"]
  },
  "innings": [
    {
      "innings_number": 1,
      "is_super_over": false,
      "batting_team_id": 8,
      "total_runs": 167,
      "total_wickets": 6,
      "overs": "20.0",
      "extras": { "total": 9, "wides": 5, "no_balls": 1, "byes": 0, "leg_byes": 3, "penalty": 0 },
      "batting": [],
      "bowling": [],
      "fall_of_wickets": []
    }
  ]
}
```

---

## 7. WebSocket Real-Time Protocol (`ws://.../ws/matches/{match_id}`)

### Connection & Resilience Lifecycle
1. **Connect / Reconnect:** Client connects to `/ws/matches/{match_id}`. Server immediately pushes a `scorecard_snapshot` event containing the full latest database-committed state and current `state_version`.
2. **Live Broadcast:** Whenever a scorer commits a delivery, correction, void, or status change to PostgreSQL, FastAPI broadcasts a JSON message to all clients subscribed to `match_id`:
```json
{
  "event": "delivery_recorded",
  "match_id": 15,
  "innings_id": 42,
  "state_version": 88,
  "timestamp_utc": "2026-12-22T15:32:10Z",
  "payload": {
    "delivery": { "delivery_id": 9041, "over": 14, "ball": 4, "label": "4", "commentary": "Driven through covers for four!" },
    "live_state": { "...": "updated live_state object matching Section 6.2" }
  }
}
```
3. **Supported Event Types:** `scorecard_snapshot`, `delivery_recorded`, `delivery_corrected`, `innings_status_changed`, `match_status_changed`, `ping`/`pong`.
4. **Gap & Reconnection Handling (React Hook `useLiveMatchWebSocket`):**
   - Exponential backoff reconnection (`1s → 2s → 4s → max 15s`).
   - If incoming `state_version > local_state_version + 1` (missed event) or after a `delivery_corrected` event, the client refreshes the full scorecard via `GET /api/v1/matches/{match_id}/scorecard` (or receives a fresh `scorecard_snapshot`) so the UI never drifts from PostgreSQL.
