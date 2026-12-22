"""Public REST routes for Points Table, NRR, Batting/Bowling/Team Stats, H2H, and Charts."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories import analytics_repo
from app.schemas.analytics import (
    BattingLeaderRow,
    BowlingLeaderRow,
    HeadToHeadResponse,
    MatchChartsResponse,
    StandingsResponse,
    TeamStatisticsResponse,
)

router = APIRouter(tags=["Standings & Analytics"])


@router.get("/standings", response_model=StandingsResponse)
def read_standings(
    season_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> StandingsResponse:
    """Automatically calculated league Points Table and official ICC Net Run Rate."""
    return analytics_repo.get_season_standings(db, season_id=season_id)


@router.get("/statistics/batting", response_model=list[BattingLeaderRow])
def read_batting_statistics(
    season_id: int | None = Query(default=None),
    metric: str = Query(
        default="most_runs",
        pattern=(
            "^(most_runs|highest_score|best_average|best_strike_rate|"
            "most_fours|most_sixes|most_fifties|most_hundreds)$"
        ),
    ),
    min_innings: int = Query(default=1, ge=1, le=50),
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[BattingLeaderRow]:
    """Database-computed batting leaderboards."""
    return analytics_repo.get_batting_leaderboard(
        db,
        season_id=season_id,
        metric=metric,
        min_innings=min_innings,
        limit=limit,
    )


@router.get("/statistics/bowling", response_model=list[BowlingLeaderRow])
def read_bowling_statistics(
    season_id: int | None = Query(default=None),
    metric: str = Query(
        default="most_wickets",
        pattern="^(most_wickets|best_figures|best_average|best_economy|best_strike_rate|most_maidens)$",
    ),
    min_overs: int = Query(default=1, ge=1, le=100),
    limit: int = Query(default=15, ge=1, le=50),
    db: Session = Depends(get_db),
) -> list[BowlingLeaderRow]:
    """Database-computed bowling leaderboards."""
    return analytics_repo.get_bowling_leaderboard(
        db,
        season_id=season_id,
        metric=metric,
        min_overs=min_overs,
        limit=limit,
    )


@router.get("/statistics/teams", response_model=TeamStatisticsResponse)
def read_team_statistics(
    season_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> TeamStatisticsResponse:
    """Franchise win percentages, highest scores, and lowest scores."""
    return analytics_repo.get_team_statistics(db, season_id=season_id)


@router.get("/statistics/head-to-head", response_model=HeadToHeadResponse)
def read_head_to_head(
    team1_id: int = Query(...),
    team2_id: int = Query(...),
    season_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> HeadToHeadResponse:
    """Head-to-head franchise record and match history."""
    return analytics_repo.get_head_to_head(
        db, team1_id=team1_id, team2_id=team2_id, season_id=season_id
    )


@router.get("/matches/{match_id}/charts", response_model=MatchChartsResponse)
def read_match_charts(
    match_id: int,
    db: Session = Depends(get_db),
) -> MatchChartsResponse:
    """Chart.js-ready Manhattan (runs/over), Worm (cumulative runs + wickets), and run breakdown."""
    return analytics_repo.get_match_charts(db, match_id=match_id)
