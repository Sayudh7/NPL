"""Integration tests for ICC NRR/Points Table, Analytics Leaderboards, Charts & Live WebSockets."""

from datetime import UTC, date, datetime

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.match import Match
from app.models.provenance import DataSource
from app.models.scoring import Delivery, Innings
from app.models.tournament import Player, Season, SeasonTeam, Team, Venue
from app.services.stats_recompute_service import recompute_match_statistics


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_points_table_official_icc_nrr_all_out_playoff_and_nr_rules(
    api_client: TestClient, seeded_db: Session
) -> None:
    """Verify exact ICC NRR rules:
    1. Team 1 all out for 120 in 16.3 overs (99 balls) -> NRR uses FULL 20.0 overs (120 balls)!
    2. Team 2 chases 121/2 in 15.0 overs (90 balls) -> NRR for Team 2 = 121/15.0 - 120/20.0 = +2.067
       NRR for Team 1 = 120/20.0 - 121/15.0 = -2.067!
    3. Playoff match between Team 1 and Team 2 must NOT affect the League Points Table!
    4. No-Result league match gives 1 point each and contributes 0 to NRR!
    """
    teams = seeded_db.execute(select(Team).order_by(Team.team_id.asc()).limit(3)).scalars().all()
    t1, t2, t3 = teams[0], teams[1], teams[2]
    venue = seeded_db.execute(select(Venue).limit(1)).scalar_one()
    source = seeded_db.execute(select(DataSource).where(DataSource.code == "npl_live")).scalar_one()

    season = Season(
        name="NPL NRR Test 2029",
        year=2029,
        start_date=date(2029, 11, 1),
        end_date=date(2029, 11, 30),
        status="ongoing",
    )
    seeded_db.add(season)
    seeded_db.flush()

    for t in (t1, t2, t3):
        seeded_db.add(
            SeasonTeam(season_id=season.season_id, team_id=t.team_id, season_display_name=t.name)
        )

    # Match 1 (League): T1 all out 120/10 in 99 balls (16.3 ov); T2 wins 121/2 in 90 balls (15.0 ov)
    m1 = Match(
        season_id=season.season_id,
        match_number=1,
        stage="league",
        venue_id=venue.venue_id,
        team1_id=t1.team_id,
        team2_id=t2.team_id,
        scheduled_start_utc=datetime(2029, 11, 1, 6, 0, tzinfo=UTC),
        status="completed",
        result_type="normal",
        winner_team_id=t2.team_id,
        win_margin_wickets=8,
        data_source_id=source.data_source_id,
    )
    seeded_db.add(m1)
    seeded_db.flush()

    inn1 = Innings(
        match_id=m1.match_id,
        innings_number=1,
        batting_team_id=t1.team_id,
        bowling_team_id=t2.team_id,
        max_legal_balls=120,
        status="completed",
        completion_reason="all_out",
        total_runs=120,
        total_wickets=10,
        legal_balls_bowled=99,  # 16.3 overs -> ALL OUT => NRR must use 120 balls (20.0 ov)!
    )
    inn2 = Innings(
        match_id=m1.match_id,
        innings_number=2,
        batting_team_id=t2.team_id,
        bowling_team_id=t1.team_id,
        max_legal_balls=120,
        target_runs=121,
        status="completed",
        completion_reason="target_chased",
        total_runs=121,
        total_wickets=2,
        legal_balls_bowled=90,  # 15.0 overs
    )
    seeded_db.add_all([inn1, inn2])
    seeded_db.flush()
    recompute_match_statistics(seeded_db, m1.match_id)

    # Match 2 (League No Result): T1 vs T3 -> 1 point each, 0 NRR change
    m2 = Match(
        season_id=season.season_id,
        match_number=2,
        stage="league",
        venue_id=venue.venue_id,
        team1_id=t1.team_id,
        team2_id=t3.team_id,
        scheduled_start_utc=datetime(2029, 11, 2, 6, 0, tzinfo=UTC),
        status="no_result",
        result_type="no_result",
        data_source_id=source.data_source_id,
    )
    seeded_db.add(m2)
    seeded_db.flush()

    # Match 3 (Playoff Final): T1 beats T2 -> MUST BE EXCLUDED from League Points Table!
    m3 = Match(
        season_id=season.season_id,
        match_number=3,
        stage="final",
        venue_id=venue.venue_id,
        team1_id=t1.team_id,
        team2_id=t2.team_id,
        scheduled_start_utc=datetime(2029, 11, 10, 6, 0, tzinfo=UTC),
        status="completed",
        result_type="normal",
        winner_team_id=t1.team_id,
        win_margin_runs=50,
        data_source_id=source.data_source_id,
    )
    seeded_db.add(m3)
    seeded_db.commit()

    res = api_client.get(f"/api/v1/standings?season_id={season.season_id}")
    assert res.status_code == 200
    rows = {r["team_id"]: r for r in res.json()["standings"]}

    # Team 2: 1 played (final excluded!), 1 win, 2 points, NRR = (121/15) - (120/20) = +2.067
    assert rows[t2.team_id]["played"] == 1
    assert rows[t2.team_id]["wins"] == 1
    assert rows[t2.team_id]["points"] == 2
    assert rows[t2.team_id]["net_run_rate"] == 2.067
    assert rows[t2.team_id]["position"] == 1

    # Team 3: 1 played (NR), 1 point, NRR = 0.000
    assert rows[t3.team_id]["played"] == 1
    assert rows[t3.team_id]["no_results"] == 1
    assert rows[t3.team_id]["points"] == 1
    assert rows[t3.team_id]["net_run_rate"] == 0.0

    # Team 1: 2 played (1 loss + 1 NR; final excluded!), 1 point, NRR = -2.067
    assert rows[t1.team_id]["played"] == 2
    assert rows[t1.team_id]["losses"] == 1
    assert rows[t1.team_id]["no_results"] == 1
    assert rows[t1.team_id]["points"] == 1
    assert rows[t1.team_id]["net_run_rate"] == -2.067

    # Verify Head-to-Head includes ALL completed matches (including Final!)
    h2h = api_client.get(
        f"/api/v1/statistics/head-to-head?team1_id={t1.team_id}&team2_id={t2.team_id}"
        f"&season_id={season.season_id}"
    )
    assert h2h.status_code == 200
    h2h_body = h2h.json()
    assert h2h_body["total_matches"] == 2
    assert h2h_body["team1_wins"] == 1
    assert h2h_body["team2_wins"] == 1


def test_websocket_live_snapshot_heartbeat_and_ball_broadcast(
    api_client: TestClient, seeded_db: Session
) -> None:
    """Verify full WebSocket flow: connect -> snapshot -> ping/pong -> live delivery broadcast."""
    settings = get_settings()
    admin_h = _login(api_client, settings.SEED_ADMIN_USERNAME, settings.SEED_ADMIN_PASSWORD)

    teams = api_client.get("/api/v1/teams").json()
    venue = api_client.get("/api/v1/venues").json()[0]
    season = api_client.post(
        "/api/v1/admin/seasons",
        headers=admin_h,
        json={
            "name": "NPL WS Test 2030",
            "year": 2030,
            "start_date": "2030-11-01",
            "end_date": "2030-11-30",
            "status": "ongoing",
        },
    ).json()

    p1 = Player(full_name="WS Striker", nationality="Nepal", playing_role="batter")
    p2 = Player(full_name="WS NonStriker", nationality="Nepal", playing_role="batter")
    p3 = Player(full_name="WS Bowler", nationality="Nepal", playing_role="bowler")
    seeded_db.add_all([p1, p2, p3])
    seeded_db.commit()

    match = api_client.post(
        "/api/v1/admin/matches",
        headers=admin_h,
        json={
            "season_id": season["season_id"],
            "match_number": 1,
            "venue_id": venue["venue_id"],
            "team1_id": teams[0]["team_id"],
            "team2_id": teams[1]["team_id"],
            "scheduled_start_utc": "2030-11-01T06:00:00Z",
        },
    ).json()
    mid = match["match_id"]

    inn = api_client.post(
        f"/api/v1/scorer/matches/{mid}/innings/start",
        headers=admin_h,
        json={
            "batting_team_id": teams[0]["team_id"],
            "bowling_team_id": teams[1]["team_id"],
            "striker_id": p1.player_id,
            "non_striker_id": p2.player_id,
            "bowler_id": p3.player_id,
        },
    ).json()

    with api_client.websocket_connect(f"/ws/matches/{mid}") as ws:
        # 1. Immediate DB-backed snapshot on connect
        snap = ws.receive_json()
        assert snap["event"] == "scorecard_snapshot"
        assert snap["payload"]["scorecard"]["live_state"]["score"] == 0

        # 2. Heartbeat ping -> pong
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["event"] == "pong"

        # 3. Scorer commits a SIX via REST API -> WebSocket client receives push!
        post_res = api_client.post(
            f"/api/v1/scorer/matches/{mid}/deliveries",
            headers=admin_h,
            json={
                "innings_id": inn["innings_id"],
                "striker_id": p1.player_id,
                "non_striker_id": p2.player_id,
                "bowler_id": p3.player_id,
                "batter_runs": 6,
                "is_boundary_six": True,
                "commentary": "Massive six down the ground!",
            },
        )
        assert post_res.status_code == 201

        pushed = ws.receive_json()
        assert pushed["event"] == "delivery_recorded"
        assert pushed["payload"]["scorecard"]["live_state"]["score"] == 6
        assert pushed["payload"]["scorecard"]["live_state"]["recent_deliveries"] == ["6"]

    # 4. Also verify Match Charts API returns Manhattan & Worm progression for this match!
    charts = api_client.get(f"/api/v1/matches/{mid}/charts")
    assert charts.status_code == 200
    series = charts.json()["innings_series"]
    assert len(series) == 1
    assert series[0]["overs"][0]["runs_in_over"] == 6
    assert series[0]["run_breakdown"]["sixes_runs"] == 6

    # 5. Verify Batting, Bowling & Team Leaderboards work BOTH with season_id AND all-time (None)
    bat_leaders = api_client.get(
        f"/api/v1/statistics/batting?season_id={season['season_id']}&metric=most_runs"
    ).json()
    assert len(bat_leaders) == 1
    assert bat_leaders[0]["runs"] == 6
    assert bat_leaders[0]["sixes"] == 1

    assert api_client.get("/api/v1/statistics/batting?metric=most_runs").status_code == 200
    assert api_client.get("/api/v1/statistics/bowling?metric=most_wickets").status_code == 200
    assert api_client.get("/api/v1/statistics/teams").status_code == 200
    assert (
        api_client.get(
            f"/api/v1/statistics/head-to-head?team1_id={teams[0]['team_id']}"
            f"&team2_id={teams[1]['team_id']}"
        ).status_code
        == 200
    )

    # Confirm delivery exists in PostgreSQL
    dlv_row = seeded_db.execute(
        select(Delivery).where(Delivery.innings_id == inn["innings_id"])
    ).scalar_one()
    assert dlv_row.total_runs == 6
