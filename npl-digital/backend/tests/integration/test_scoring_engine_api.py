"""PostgreSQL integration tests for the Ball-by-Ball Scoring Engine, Audit Trail & Scorecards."""

from fastapi.testclient import TestClient

from app.core.config import get_settings


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _setup_scheduled_match(client: TestClient, admin_headers: dict[str, str]) -> dict[str, int]:
    teams = client.get("/api/v1/teams").json()
    venue = client.get("/api/v1/venues").json()[0]
    team1_id, team2_id = teams[0]["team_id"], teams[1]["team_id"]

    season = client.post(
        "/api/v1/admin/seasons",
        headers=admin_headers,
        json={
            "name": "NPL Live Test 2028",
            "year": 2028,
            "start_date": "2028-11-01",
            "end_date": "2028-11-30",
            "status": "ongoing",
        },
    ).json()

    # Create 6 players (3 batters Team 1, 3 bowlers/batters Team 2)
    players = []
    for idx in range(1, 7):
        p = client.post(
            "/api/v1/admin/players",
            headers=admin_headers,
            json={
                "full_name": f"Live Player {idx}",
                "nationality": "Nepal",
                "playing_role": "all_rounder",
            },
        ).json()
        players.append(p["player_id"])

    match = client.post(
        "/api/v1/admin/matches",
        headers=admin_headers,
        json={
            "season_id": season["season_id"],
            "match_number": 1,
            "stage": "league",
            "venue_id": venue["venue_id"],
            "team1_id": team1_id,
            "team2_id": team2_id,
            "scheduled_start_utc": "2028-11-01T06:00:00Z",
            "scheduled_overs": 1,  # 1-over test match for fast complete lifecycle verification
        },
    ).json()

    return {
        "match_id": match["match_id"],
        "team1_id": team1_id,
        "team2_id": team2_id,
        "b1": players[0],
        "b2": players[1],
        "b3": players[2],
        "bw1": players[3],
        "bw2": players[4],
        "f1": players[5],
    }


def test_unassigned_scorer_is_blocked_until_assigned(api_client: TestClient) -> None:
    settings = get_settings()
    admin_h = _login(api_client, settings.SEED_ADMIN_USERNAME, settings.SEED_ADMIN_PASSWORD)
    scorer_h = _login(api_client, settings.SEED_SCORER_USERNAME, settings.SEED_SCORER_PASSWORD)
    ctx = _setup_scheduled_match(api_client, admin_h)

    # Unassigned scorer must receive 403 MATCH_NOT_ASSIGNED
    blocked = api_client.post(
        f"/api/v1/scorer/matches/{ctx['match_id']}/toss",
        headers=scorer_h,
        json={"toss_winner_team_id": ctx["team1_id"], "toss_decision": "bat"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "MATCH_NOT_ASSIGNED"

    # Admin assigns scorer -> now scorer succeeds!
    users = api_client.get("/api/v1/admin/users", headers=admin_h).json()
    scorer_id = next(u["user_id"] for u in users if u["username"] == settings.SEED_SCORER_USERNAME)
    assign = api_client.post(
        f"/api/v1/admin/matches/{ctx['match_id']}/scorers",
        headers=admin_h,
        json={"user_id": scorer_id},
    )
    assert assign.status_code == 201

    allowed = api_client.post(
        f"/api/v1/scorer/matches/{ctx['match_id']}/toss",
        headers=scorer_h,
        json={"toss_winner_team_id": ctx["team1_id"], "toss_decision": "bat"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["status"] == "toss"


def test_end_to_end_live_scoring_idempotency_correction_audit_and_scorecard(
    api_client: TestClient,
) -> None:
    settings = get_settings()
    admin_h = _login(api_client, settings.SEED_ADMIN_USERNAME, settings.SEED_ADMIN_PASSWORD)
    ctx = _setup_scheduled_match(api_client, admin_h)
    mid = ctx["match_id"]

    # 1. Start Innings 1 (1 over = 6 legal balls)
    inn1 = api_client.post(
        f"/api/v1/scorer/matches/{mid}/innings/start",
        headers=admin_h,
        json={
            "batting_team_id": ctx["team1_id"],
            "bowling_team_id": ctx["team2_id"],
            "striker_id": ctx["b1"],
            "non_striker_id": ctx["b2"],
            "bowler_id": ctx["bw1"],
        },
    )
    assert inn1.status_code == 201
    inn1_id = inn1.json()["innings_id"]

    # 2. Ball 1: FOUR with Idempotency-Key + Duplicate Retry check
    ball1_payload = {
        "innings_id": inn1_id,
        "striker_id": ctx["b1"],
        "non_striker_id": ctx["b2"],
        "bowler_id": ctx["bw1"],
        "batter_runs": 4,
        "is_boundary_four": True,
        "commentary": "Crisp cover drive for four!",
    }
    res1 = api_client.post(
        f"/api/v1/scorer/matches/{mid}/deliveries",
        headers={**admin_h, "Idempotency-Key": "ball-001-key"},
        json=ball1_payload,
    )
    assert res1.status_code == 201
    d1 = res1.json()
    assert d1["innings_total_runs"] == 4
    assert d1["idempotent_replay"] is False

    # Retry with exact same Idempotency-Key -> does NOT duplicate!
    res1_retry = api_client.post(
        f"/api/v1/scorer/matches/{mid}/deliveries",
        headers={**admin_h, "Idempotency-Key": "ball-001-key"},
        json=ball1_payload,
    )
    assert res1_retry.status_code == 201
    assert res1_retry.json()["delivery_id"] == d1["delivery_id"]
    assert res1_retry.json()["idempotent_replay"] is True
    assert res1_retry.json()["innings_total_runs"] == 4

    # 3. Composite Extra: No-Ball (1) + 4 Byes = 5 extras; bowler charged only 1!
    res_nb = api_client.post(
        f"/api/v1/scorer/matches/{mid}/deliveries",
        headers=admin_h,
        json={
            "innings_id": inn1_id,
            "striker_id": ctx["b1"],
            "non_striker_id": ctx["b2"],
            "bowler_id": ctx["bw1"],
            "batter_runs": 0,
            "extras": [
                {"extra_type": "no_ball", "runs": 1},
                {"extra_type": "bye", "runs": 4},
            ],
        },
    )
    assert res_nb.status_code == 201
    assert res_nb.json()["is_legal_delivery"] is False
    assert res_nb.json()["innings_total_runs"] == 9
    assert res_nb.json()["innings_overs_display"] == "0.1"  # Still 0.1 overs!

    # 4. Controlled Correction: Ball 1 was actually 2 runs, not 4!
    corr = api_client.put(
        f"/api/v1/scorer/matches/{mid}/deliveries/{d1['delivery_id']}",
        headers=admin_h,
        json={
            "batter_runs": 2,
            "is_boundary_four": False,
            "reason": "Third umpire confirmed fielder saved boundary; 2 runs only.",
        },
    )
    assert corr.status_code == 200
    assert corr.json()["innings_total_runs"] == 7  # 2 + 5 = 7!

    # Verify Audit Trail logged both create and correct
    audits = api_client.get(f"/api/v1/scorer/matches/{mid}/audit-logs", headers=admin_h).json()
    actions = [a["action"] for a in audits]
    assert "correct" in actions
    assert "create" in actions

    # 5. Ball 2 (legal): Wicket (Bowled) -> b3 comes in
    res_w = api_client.post(
        f"/api/v1/scorer/matches/{mid}/deliveries",
        headers=admin_h,
        json={
            "innings_id": inn1_id,
            "striker_id": ctx["b1"],
            "non_striker_id": ctx["b2"],
            "bowler_id": ctx["bw1"],
            "wicket": {"dismissed_player_id": ctx["b1"], "dismissal_type": "bowled"},
            "next_batter_id": ctx["b3"],
        },
    )
    assert res_w.status_code == 201
    assert res_w.json()["innings_total_wickets"] == 1
    assert res_w.json()["next_striker_id"] == ctx["b3"]

    # 6. Finish remaining 4 legal balls (dot, dot, dot, dot) -> auto-completes 1-over innings!
    for i in range(4):
        r = api_client.post(
            f"/api/v1/scorer/matches/{mid}/deliveries",
            headers=admin_h,
            json={
                "innings_id": inn1_id,
                "striker_id": ctx["b3"],
                "non_striker_id": ctx["b2"],
                "bowler_id": ctx["bw1"],
                "batter_runs": 0,
            },
        )
        assert r.status_code == 201
        if i == 3:
            assert r.json()["innings_completed"] is True
            assert r.json()["completion_reason"] == "overs_completed"

    # 7. Verify SQL-backed Scorecard & Commentary
    sc = api_client.get(f"/api/v1/matches/{mid}/scorecard")
    assert sc.status_code == 200
    sc_body = sc.json()
    inn1_sc = sc_body["innings"][0]
    assert inn1_sc["total_runs"] == 7
    assert inn1_sc["total_wickets"] == 1
    assert inn1_sc["overs"] == "1.0"
    assert inn1_sc["extras"]["no_balls"] == 1
    assert inn1_sc["extras"]["byes"] == 4
    # Bowler conceded 2 (batter) + 1 (no-ball) = 3 runs (NOT the 4 byes!)
    assert inn1_sc["bowling"][0]["runs"] == 3
    assert inn1_sc["bowling"][0]["wickets"] == 1
    # Batter 1 faced 3 balls: corrected 2 + no-ball (counts as faced!) + bowled ball
    b1_row = next(b for b in inn1_sc["batting"] if b["player_id"] == ctx["b1"])
    assert b1_row["runs"] == 2
    assert b1_row["balls"] == 3
    assert len(inn1_sc["fall_of_wickets"]) == 1
    assert inn1_sc["fall_of_wickets"][0]["score"] == 7
    assert inn1_sc["fall_of_wickets"][0]["overs"] == "0.2"

    comm = api_client.get(f"/api/v1/matches/{mid}/commentary").json()
    assert len(comm) == 7  # 6 legal + 1 no-ball

    # 8. Innings 2: Team 2 chases target 8 in 2 balls (6 + 2) -> target_chased -> Complete Match!
    inn2 = api_client.post(
        f"/api/v1/scorer/matches/{mid}/innings/start",
        headers=admin_h,
        json={
            "batting_team_id": ctx["team2_id"],
            "bowling_team_id": ctx["team1_id"],
            "striker_id": ctx["bw1"],
            "non_striker_id": ctx["bw2"],
            "bowler_id": ctx["b1"],
        },
    ).json()
    assert inn2["target_runs"] == 8

    api_client.post(
        f"/api/v1/scorer/matches/{mid}/deliveries",
        headers=admin_h,
        json={
            "innings_id": inn2["innings_id"],
            "striker_id": ctx["bw1"],
            "non_striker_id": ctx["bw2"],
            "bowler_id": ctx["b1"],
            "batter_runs": 6,
            "is_boundary_six": True,
        },
    )
    chase_win = api_client.post(
        f"/api/v1/scorer/matches/{mid}/deliveries",
        headers=admin_h,
        json={
            "innings_id": inn2["innings_id"],
            "striker_id": ctx["bw1"],
            "non_striker_id": ctx["bw2"],
            "bowler_id": ctx["b1"],
            "batter_runs": 2,
        },
    )
    assert chase_win.status_code == 201
    assert chase_win.json()["innings_completed"] is True
    assert chase_win.json()["completion_reason"] == "target_chased"

    finalized = api_client.post(
        f"/api/v1/scorer/matches/{mid}/complete",
        headers=admin_h,
        json={"player_of_match_id": ctx["bw1"]},
    )
    assert finalized.status_code == 200
    assert finalized.json()["winner_team_id"] == ctx["team2_id"]
    assert "won by 10 wickets" in finalized.json()["result_summary"]
