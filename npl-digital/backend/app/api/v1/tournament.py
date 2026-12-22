"""Public read endpoints for seasons, venues, teams, and players."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.common import PaginatedResponse
from app.schemas.match import TeamFullDetail
from app.schemas.tournament import PlayerSummary, SeasonOut, TeamSummary, VenueOut
from app.services.match_service import get_team_full_detail
from app.services.tournament_service import (
    list_players,
    list_seasons,
    list_teams,
    list_venues,
)

router = APIRouter(tags=["Tournament"])


@router.get("/seasons", response_model=list[SeasonOut])
def get_seasons(
    status: str | None = Query(default=None, pattern="^(upcoming|ongoing|completed)$"),
    db: Session = Depends(get_db),
) -> list[SeasonOut]:
    """List all NPL seasons ordered newest first."""
    return list_seasons(db, status_filter=status)


@router.get("/venues", response_model=list[VenueOut])
def get_venues(db: Session = Depends(get_db)) -> list[VenueOut]:
    """List all cricket venues."""
    return list_venues(db)


@router.get("/teams", response_model=list[TeamSummary])
def get_teams(
    active_only: bool = Query(default=True),
    db: Session = Depends(get_db),
) -> list[TeamSummary]:
    """List participating NPL franchise teams."""
    return list_teams(db, active_only=active_only)


@router.get("/teams/{team_id}", response_model=TeamFullDetail)
def get_team(
    team_id: int,
    season_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> TeamFullDetail:
    """Fetch a single team's details, seasonal squad, captain, and computed match record."""
    return get_team_full_detail(db, team_id=team_id, season_id=season_id)


@router.get("/players", response_model=PaginatedResponse[PlayerSummary])
def get_players(
    role: str | None = Query(
        default=None,
        pattern="^(batter|bowler|all_rounder|wicketkeeper_batter)$",
    ),
    search: str | None = Query(default=None, min_length=1, max_length=100),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[PlayerSummary]:
    """List players with optional role/name filtering and pagination."""
    return list_players(db, role=role, search=search, page=page, page_size=page_size)
