"""PostgreSQL integration tests for Admin CRUD, RBAC, Match Centre, Players, and Home APIs."""

from fastapi.testclient import TestClient

from app.core.config import get_settings


def _auth_header(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_admin_endpoints_reject_public_and_scorer_users(api_client: TestClient) -> None:
    settings = get_settings()

    # Unauthenticated request -> 401
    res_unauth = api_client.get("/api/v1/admin/dashboard/summary")
    assert res_unauth.status_code == 401

    # Scorer user -> 403
    scorer_headers = _auth_header(
        api_client, settings.SEED_SCORER_USERNAME, settings.SEED_SCORER_PASSWORD
    )
    res_forbidden = api_client.get("/api/v1/admin/dashboard/summary", headers=scorer_headers)
    assert res_forbidden.status_code == 403
    assert res_forbidden.json()["error"]["code"] == "ADMIN_ROLE_REQUIRED"

    res_post = api_client.post(
        "/api/v1/admin/players",
        headers=scorer_headers,
        json={"full_name": "Blocked Player", "nationality": "Nepal", "playing_role": "batter"},
    )
    assert res_post.status_code == 403


def test_full_tournament_setup_and_public_read_flow(api_client: TestClient) -> None:
    settings = get_settings()
    admin_headers = _auth_header(
        api_client, settings.SEED_ADMIN_USERNAME, settings.SEED_ADMIN_PASSWORD
    )

    teams = api_client.get("/api/v1/teams").json()
    venues = api_client.get("/api/v1/venues").json()
    team1 = teams[0]
    team2 = teams[1]
    venue = venues[0]

    # 1. Create Season
    s_res = api_client.post(
        "/api/v1/admin/seasons",
        headers=admin_headers,
        json={
            "name": "NPL 2027 Test",
            "year": 2027,
            "start_date": "2027-11-01",
            "end_date": "2027-11-30",
            "status": "upcoming",
        },
    )
    assert s_res.status_code == 201
    season_id = s_res.json()["season_id"]

    # Duplicate season year -> 409 CONFLICT (clean error envelope, not 500)
    dup_season = api_client.post(
        "/api/v1/admin/seasons",
        headers=admin_headers,
        json={
            "name": "NPL 2027 Duplicate",
            "year": 2027,
            "start_date": "2027-11-01",
            "end_date": "2027-11-30",
        },
    )
    assert dup_season.status_code == 409
    assert dup_season.json()["error"]["code"] == "SEASON_CONFLICT"

    # 2. Create Players
    p1 = api_client.post(
        "/api/v1/admin/players",
        headers=admin_headers,
        json={
            "full_name": "Rohit Paudel Test",
            "nationality": "Nepal",
            "playing_role": "batter",
            "batting_style": "right_hand",
        },
    ).json()
    p2 = api_client.post(
        "/api/v1/admin/players",
        headers=admin_headers,
        json={
            "full_name": "Karan KC Test",
            "nationality": "Nepal",
            "playing_role": "all_rounder",
            "batting_style": "right_hand",
            "bowling_style": "Right-arm fast-medium",
        },
    ).json()

    # 3. Register Season-Teams & Squad
    st1 = api_client.post(
        f"/api/v1/admin/seasons/{season_id}/teams",
        headers=admin_headers,
        json={
            "team_id": team1["team_id"],
            "captain_player_id": p1["player_id"],
            "head_coach": "Coach One",
        },
    )
    assert st1.status_code == 201
    season_team1_id = st1.json()["season_team_id"]

    squad_res = api_client.post(
        f"/api/v1/admin/season-teams/{season_team1_id}/squads",
        headers=admin_headers,
        json={"player_id": p1["player_id"], "jersey_number": 17, "acquisition_type": "marquee"},
    )
    assert squad_res.status_code == 201

    # Verify Team Full Detail includes captain & squad
    team_detail = api_client.get(
        f"/api/v1/teams/{team1['team_id']}?season_id={season_id}"
    )
    assert team_detail.status_code == 200
    td_body = team_detail.json()
    assert td_body["captain_name"] == "Rohit Paudel Test"
    assert len(td_body["squad"]) == 1
    assert td_body["squad"][0]["is_captain"] is True

    # Verify Player Detail includes team history
    player_detail = api_client.get(f"/api/v1/players/{p1['player_id']}")
    assert player_detail.status_code == 200
    pd_body = player_detail.json()
    assert pd_body["current_team"]["team_id"] == team1["team_id"]
    assert len(pd_body["team_history"]) == 1

    # 4. Schedule Match (reject identical teams first)
    bad_match = api_client.post(
        "/api/v1/admin/matches",
        headers=admin_headers,
        json={
            "season_id": season_id,
            "match_number": 1,
            "venue_id": venue["venue_id"],
            "team1_id": team1["team_id"],
            "team2_id": team1["team_id"],
            "scheduled_start_utc": "2027-11-01T06:15:00Z",
        },
    )
    assert bad_match.status_code == 400
    assert bad_match.json()["error"]["code"] == "INVALID_MATCH_TEAMS"

    m_res = api_client.post(
        "/api/v1/admin/matches",
        headers=admin_headers,
        json={
            "season_id": season_id,
            "match_number": 1,
            "stage": "league",
            "venue_id": venue["venue_id"],
            "team1_id": team1["team_id"],
            "team2_id": team2["team_id"],
            "scheduled_start_utc": "2027-11-01T06:15:00Z",
        },
    )
    assert m_res.status_code == 201
    match_id = m_res.json()["match_id"]

    # 5. Set Playing XI & Assign Scorer
    xi_res = api_client.put(
        f"/api/v1/admin/matches/{match_id}/playing-xi",
        headers=admin_headers,
        json={
            "team_id": team1["team_id"],
            "players": [
                {
                    "player_id": p1["player_id"],
                    "is_captain": True,
                    "batting_position": 1,
                }
            ],
        },
    )
    assert xi_res.status_code == 200
    assert len(xi_res.json()["team1_playing_xi"]) == 1

    users = api_client.get("/api/v1/admin/users", headers=admin_headers).json()
    scorer_user = next(u for u in users if u["role"] == "scorer")
    assign_res = api_client.post(
        f"/api/v1/admin/matches/{match_id}/scorers",
        headers=admin_headers,
        json={"user_id": scorer_user["user_id"]},
    )
    assert assign_res.status_code == 201

    # 6. Publish Announcement
    ann_res = api_client.post(
        "/api/v1/admin/announcements",
        headers=admin_headers,
        json={
            "season_id": season_id,
            "title": "NPL 2027 Schedule Announced",
            "category": "schedule_update",
            "summary": "Official fixtures released for NPL 2027.",
            "content": "The Cricket Association of Nepal has released the full schedule.",
            "is_published": True,
        },
    )
    assert ann_res.status_code == 201

    # 7. Verify Public Match Centre, Announcements, Home Summary & Admin KPIs
    upcoming = api_client.get(f"/api/v1/matches?season_id={season_id}&category=upcoming")
    assert upcoming.status_code == 200
    assert upcoming.json()["meta"]["total_items"] == 1

    home = api_client.get(f"/api/v1/home?season_id={season_id}")
    assert home.status_code == 200
    home_body = home.json()
    assert home_body["active_season"]["season_id"] == season_id
    assert len(home_body["upcoming_matches"]) == 1
    assert len(home_body["announcements"]) == 1

    kpi = api_client.get("/api/v1/admin/dashboard/summary", headers=admin_headers)
    assert kpi.status_code == 200
    assert kpi.json()["matches_scheduled"] >= 1
    assert kpi.json()["players_count"] >= 2
    assert p2["player_id"] > 0
