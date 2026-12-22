"""Integration tests for Foundation REST APIs (Health, Auth, RBAC, Public Read)."""

from fastapi.testclient import TestClient

from app.core.config import get_settings


def test_health_endpoint_connects_to_postgres(api_client: TestClient) -> None:
    res = api_client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"


def test_teams_list_returns_all_eight_npl_franchises(api_client: TestClient) -> None:
    res = api_client.get("/api/v1/teams")
    assert res.status_code == 200
    teams = res.json()
    assert len(teams) == 8
    short_names = {t["short_name"] for t in teams}
    assert short_names == {"BK", "CR", "JB", "KG", "KY", "LL", "PA", "SR"}


def test_team_detail_and_not_found_envelope(api_client: TestClient) -> None:
    teams = api_client.get("/api/v1/teams").json()
    first_id = teams[0]["team_id"]

    res = api_client.get(f"/api/v1/teams/{first_id}")
    assert res.status_code == 200
    detail = res.json()
    assert detail["team_id"] == first_id
    assert detail["record"] == {
        "matches_played": 0,
        "wins": 0,
        "losses": 0,
        "no_results": 0,
    }

    missing = api_client.get("/api/v1/teams/999999")
    assert missing.status_code == 404
    err = missing.json()
    assert err["error"]["code"] == "TEAM_NOT_FOUND"


def test_venues_and_players_endpoints(api_client: TestClient) -> None:
    venues = api_client.get("/api/v1/venues").json()
    assert len(venues) == 1
    assert "Tribhuvan University" in venues[0]["name"]

    players = api_client.get("/api/v1/players?page=1&page_size=10")
    assert players.status_code == 200
    body = players.json()
    assert body["items"] == []
    assert body["meta"]["page"] == 1
    assert body["meta"]["total_items"] == 0


def test_auth_login_me_and_rbac_enforcement(api_client: TestClient) -> None:
    settings = get_settings()

    # Unauthenticated request rejected
    unauth = api_client.get("/api/v1/auth/me")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    # Bad password rejected
    bad_login = api_client.post(
        "/api/v1/auth/login",
        json={"username": settings.SEED_ADMIN_USERNAME, "password": "wrong-password"},
    )
    assert bad_login.status_code == 401
    assert bad_login.json()["error"]["code"] == "INVALID_CREDENTIALS"

    # Admin login succeeds and never leaks password_hash
    admin_login = api_client.post(
        "/api/v1/auth/login",
        json={
            "username": settings.SEED_ADMIN_USERNAME,
            "password": settings.SEED_ADMIN_PASSWORD,
        },
    )
    assert admin_login.status_code == 200
    admin_payload = admin_login.json()
    assert admin_payload["user"]["role"] == "admin"
    assert "password_hash" not in admin_payload["user"]
    admin_headers = {"Authorization": f"Bearer {admin_payload['access_token']}"}

    # Admin can access /auth/me and /auth/admin-check
    me_res = api_client.get("/api/v1/auth/me", headers=admin_headers)
    assert me_res.status_code == 200
    assert me_res.json()["username"] == settings.SEED_ADMIN_USERNAME

    admin_check = api_client.get("/api/v1/auth/admin-check", headers=admin_headers)
    assert admin_check.status_code == 200

    # Scorer login succeeds, can access /auth/me, but is BLOCKED (403) from /auth/admin-check
    scorer_login = api_client.post(
        "/api/v1/auth/login",
        json={
            "username": settings.SEED_SCORER_USERNAME,
            "password": settings.SEED_SCORER_PASSWORD,
        },
    )
    assert scorer_login.status_code == 200
    scorer_headers = {"Authorization": f"Bearer {scorer_login.json()['access_token']}"}

    assert api_client.get("/api/v1/auth/me", headers=scorer_headers).status_code == 200
    forbidden = api_client.get("/api/v1/auth/admin-check", headers=scorer_headers)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ADMIN_ROLE_REQUIRED"
