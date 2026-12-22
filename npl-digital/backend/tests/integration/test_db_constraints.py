"""PostgreSQL relational integrity, constraint, partial index, and view tests."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.match import Match
from app.models.provenance import DataSource
from app.models.scoring import Delivery, DeliveryExtra, Innings, Wicket
from app.models.tournament import Player, Season, Team, Venue


def _create_match_context(db: Session) -> dict[str, int]:
    """Create minimal valid Season, Match, Players, and Innings inside the test transaction."""
    teams = db.execute(select(Team).order_by(Team.team_id.asc()).limit(2)).scalars().all()
    venue = db.execute(select(Venue).limit(1)).scalar_one()
    source = db.execute(
        select(DataSource).where(DataSource.code == "npl_live")
    ).scalar_one()

    season = Season(
        name="NPL Test Season 2026",
        year=2026,
        start_date=date(2026, 10, 26),
        end_date=date(2026, 11, 21),
        status="ongoing",
    )
    db.add(season)
    db.flush()

    p1 = Player(full_name="Test Batter One", nationality="Nepal", playing_role="batter")
    p2 = Player(full_name="Test Batter Two", nationality="Nepal", playing_role="batter")
    p3 = Player(full_name="Test Bowler One", nationality="Nepal", playing_role="bowler")
    db.add_all([p1, p2, p3])
    db.flush()

    match = Match(
        season_id=season.season_id,
        match_number=1,
        stage="league",
        venue_id=venue.venue_id,
        team1_id=teams[0].team_id,
        team2_id=teams[1].team_id,
        scheduled_start_utc=datetime(2026, 10, 26, 6, 0, tzinfo=UTC),
        status="live",
        data_source_id=source.data_source_id,
        external_match_id="test_match_001",
    )
    db.add(match)
    db.flush()

    innings = Innings(
        match_id=match.match_id,
        innings_number=1,
        batting_team_id=teams[0].team_id,
        bowling_team_id=teams[1].team_id,
        status="in_progress",
    )
    db.add(innings)
    db.flush()

    return {
        "season_id": season.season_id,
        "venue_id": venue.venue_id,
        "source_id": source.data_source_id,
        "team1_id": teams[0].team_id,
        "team2_id": teams[1].team_id,
        "match_id": match.match_id,
        "innings_id": innings.innings_id,
        "p1_id": p1.player_id,
        "p2_id": p2.player_id,
        "p3_id": p3.player_id,
    }


def test_match_rejects_identical_teams(seeded_db: Session) -> None:
    ctx = _create_match_context(seeded_db)
    bad_match = Match(
        season_id=ctx["season_id"],
        match_number=2,
        venue_id=ctx["venue_id"],
        team1_id=ctx["team1_id"],
        team2_id=ctx["team1_id"],  # Invalid: same team playing itself
        scheduled_start_utc=datetime(2026, 10, 27, 6, 0, tzinfo=UTC),
        data_source_id=ctx["source_id"],
    )
    seeded_db.add(bad_match)
    with pytest.raises(IntegrityError):
        seeded_db.flush()
    seeded_db.rollback()


def test_match_rejects_duplicate_external_id_per_source(seeded_db: Session) -> None:
    ctx = _create_match_context(seeded_db)
    dup_match = Match(
        season_id=ctx["season_id"],
        match_number=99,
        venue_id=ctx["venue_id"],
        team1_id=ctx["team1_id"],
        team2_id=ctx["team2_id"],
        scheduled_start_utc=datetime(2026, 10, 28, 6, 0, tzinfo=UTC),
        data_source_id=ctx["source_id"],
        external_match_id="test_match_001",  # Duplicate external_match_id for same source
    )
    seeded_db.add(dup_match)
    with pytest.raises(IntegrityError):
        seeded_db.flush()
    seeded_db.rollback()


def test_innings_enforces_single_live_innings_per_match(seeded_db: Session) -> None:
    ctx = _create_match_context(seeded_db)
    second_live = Innings(
        match_id=ctx["match_id"],
        innings_number=2,
        batting_team_id=ctx["team2_id"],
        bowling_team_id=ctx["team1_id"],
        status="in_progress",  # Innings 1 is already in_progress
    )
    seeded_db.add(second_live)
    with pytest.raises(IntegrityError):
        seeded_db.flush()
    seeded_db.rollback()


def test_delivery_partial_unique_allows_void_and_replacement(seeded_db: Session) -> None:
    ctx = _create_match_context(seeded_db)
    d1 = Delivery(
        innings_id=ctx["innings_id"],
        innings_sequence=1,
        over_number=1,
        ball_in_over=1,
        legal_ball_in_over=1,
        striker_id=ctx["p1_id"],
        non_striker_id=ctx["p2_id"],
        bowler_id=ctx["p3_id"],
        batter_runs=4,
        extra_runs=0,
        total_runs=4,
        bowler_conceded_runs=4,
        is_legal_delivery=True,
        counts_as_ball_faced=True,
        is_boundary_four=True,
        is_active=True,
    )
    seeded_db.add(d1)
    seeded_db.flush()

    # Duplicate active sequence must fail
    savepoint = seeded_db.begin_nested()
    dup = Delivery(
        innings_id=ctx["innings_id"],
        innings_sequence=1,
        over_number=1,
        ball_in_over=2,
        legal_ball_in_over=2,
        striker_id=ctx["p1_id"],
        non_striker_id=ctx["p2_id"],
        bowler_id=ctx["p3_id"],
        total_runs=0,
        is_active=True,
    )
    seeded_db.add(dup)
    with pytest.raises(IntegrityError):
        seeded_db.flush()
    savepoint.rollback()

    # Voiding d1 allows a clean replacement at the same sequence/over/ball
    d1.is_active = False
    seeded_db.flush()

    replacement = Delivery(
        innings_id=ctx["innings_id"],
        innings_sequence=1,
        over_number=1,
        ball_in_over=1,
        legal_ball_in_over=1,
        striker_id=ctx["p1_id"],
        non_striker_id=ctx["p2_id"],
        bowler_id=ctx["p3_id"],
        batter_runs=1,
        extra_runs=0,
        total_runs=1,
        bowler_conceded_runs=1,
        is_legal_delivery=True,
        counts_as_ball_faced=True,
        is_active=True,
    )
    seeded_db.add(replacement)
    seeded_db.flush()
    assert replacement.delivery_id != d1.delivery_id


def test_composite_extras_and_bowler_charge_constraint(seeded_db: Session) -> None:
    ctx = _create_match_context(seeded_db)
    # No-Ball (1) + 4 Byes = 5 extras; only 1 run charged to bowler
    delivery = Delivery(
        innings_id=ctx["innings_id"],
        innings_sequence=1,
        over_number=1,
        ball_in_over=1,
        legal_ball_in_over=None,
        striker_id=ctx["p1_id"],
        non_striker_id=ctx["p2_id"],
        bowler_id=ctx["p3_id"],
        batter_runs=0,
        extra_runs=5,
        total_runs=5,
        bowler_conceded_runs=1,
        is_legal_delivery=False,
        counts_as_ball_faced=True,  # MCC Law: No-Ball counts as ball faced
    )
    seeded_db.add(delivery)
    seeded_db.flush()

    e1 = DeliveryExtra(
        delivery_id=delivery.delivery_id,
        extra_type="no_ball",
        runs=1,
        charged_to_bowler=True,
    )
    e2 = DeliveryExtra(
        delivery_id=delivery.delivery_id,
        extra_type="bye",
        runs=4,
        charged_to_bowler=False,
    )
    seeded_db.add_all([e1, e2])
    seeded_db.flush()

    # Marking a leg_bye as charged_to_bowler=True must violate CHECK constraint
    savepoint = seeded_db.begin_nested()
    bad_extra = DeliveryExtra(
        delivery_id=delivery.delivery_id,
        extra_type="leg_bye",
        runs=1,
        charged_to_bowler=True,
    )
    seeded_db.add(bad_extra)
    with pytest.raises(IntegrityError):
        seeded_db.flush()
    savepoint.rollback()


def test_wicket_constraints_and_fall_of_wickets_view(seeded_db: Session) -> None:
    ctx = _create_match_context(seeded_db)
    delivery = Delivery(
        innings_id=ctx["innings_id"],
        innings_sequence=1,
        over_number=1,
        ball_in_over=1,
        legal_ball_in_over=1,
        striker_id=ctx["p1_id"],
        non_striker_id=ctx["p2_id"],
        bowler_id=ctx["p3_id"],
        batter_runs=0,
        extra_runs=0,
        total_runs=0,
        bowler_conceded_runs=0,
        is_legal_delivery=True,
        counts_as_ball_faced=True,
    )
    seeded_db.add(delivery)
    seeded_db.flush()

    # Run-out credited to bowler must fail CHECK constraint
    savepoint = seeded_db.begin_nested()
    bad_wicket = Wicket(
        delivery_id=delivery.delivery_id,
        innings_id=ctx["innings_id"],
        wicket_number=1,
        dismissed_player_id=ctx["p1_id"],
        dismissal_type="run_out",
        bowler_id=ctx["p3_id"],
        credited_to_bowler=True,  # Invalid under MCC Laws
        counts_as_team_wicket=True,
        team_score_at_fall=15,
        legal_balls_at_fall=14,
    )
    seeded_db.add(bad_wicket)
    with pytest.raises(IntegrityError):
        seeded_db.flush()
    savepoint.rollback()

    # Valid bowled wicket + retired_hurt (excluded from FOW view)
    w_bowled = Wicket(
        delivery_id=delivery.delivery_id,
        innings_id=ctx["innings_id"],
        wicket_number=1,
        dismissed_player_id=ctx["p1_id"],
        dismissal_type="bowled",
        bowler_id=ctx["p3_id"],
        credited_to_bowler=True,
        counts_as_team_wicket=True,
        team_score_at_fall=15,
        legal_balls_at_fall=14,  # 2.2 overs
    )
    w_hurt = Wicket(
        delivery_id=delivery.delivery_id,
        innings_id=ctx["innings_id"],
        wicket_number=None,
        dismissed_player_id=ctx["p2_id"],
        dismissal_type="retired_hurt",
        credited_to_bowler=False,
        counts_as_team_wicket=False,
        team_score_at_fall=15,
        legal_balls_at_fall=14,
    )
    seeded_db.add_all([w_bowled, w_hurt])
    seeded_db.flush()

    fow_rows = seeded_db.execute(
        text(
            "SELECT wicket_number, dismissed_player_name, overs_at_fall, team_score_at_fall "
            "FROM v_fall_of_wickets WHERE innings_id = :iid"
        ),
        {"iid": ctx["innings_id"]},
    ).all()

    assert len(fow_rows) == 1
    assert fow_rows[0].wicket_number == 1
    assert fow_rows[0].dismissed_player_name == "Test Batter One"
    assert fow_rows[0].overs_at_fall == "2.2"
    assert fow_rows[0].team_score_at_fall == 15
