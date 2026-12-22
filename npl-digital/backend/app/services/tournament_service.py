"""Read services for seasons, teams, players, and venues."""

import math

from fastapi import status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.models.match import Match
from app.models.tournament import Player, Season, Team, Venue
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.tournament import (
    PlayerSummary,
    SeasonOut,
    TeamDetail,
    TeamRecordSummary,
    TeamSummary,
    VenueOut,
)


def list_seasons(db: Session, status_filter: str | None = None) -> list[SeasonOut]:
    """Return all seasons ordered newest-first, optionally filtered by status."""
    stmt = select(Season).order_by(Season.year.desc())
    if status_filter:
        stmt = stmt.where(Season.status == status_filter)
    rows = db.execute(stmt).scalars().all()
    return [SeasonOut.model_validate(row) for row in rows]


def list_venues(db: Session) -> list[VenueOut]:
    """Return all cricket venues ordered alphabetically."""
    rows = db.execute(select(Venue).order_by(Venue.name.asc())).scalars().all()
    return [VenueOut.model_validate(row) for row in rows]


def list_teams(db: Session, active_only: bool = True) -> list[TeamSummary]:
    """Return participating NPL franchise teams."""
    stmt = select(Team).order_by(Team.name.asc())
    if active_only:
        stmt = stmt.where(Team.is_active.is_(True))
    rows = db.execute(stmt).scalars().all()
    return [TeamSummary.model_validate(row) for row in rows]


def get_team_detail(db: Session, team_id: int) -> TeamDetail:
    """Return franchise team details along with database-calculated match record."""
    team = db.execute(select(Team).where(Team.team_id == team_id)).scalar_one_or_none()
    if team is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="TEAM_NOT_FOUND",
            message=f"Team with id {team_id} was not found.",
        )

    record_stmt = select(
        func.count(Match.match_id).label("matches_played"),
        func.coalesce(
            func.sum(case((Match.winner_team_id == team_id, 1), else_=0)), 0
        ).label("wins"),
        func.coalesce(
            func.sum(
                case(
                    (
                        (Match.winner_team_id.is_not(None))
                        & (Match.winner_team_id != team_id),
                        1,
                    ),
                    else_=0,
                )
            ),
            0,
        ).label("losses"),
        func.coalesce(
            func.sum(case((Match.result_type.in_(["no_result", "abandoned"]), 1), else_=0)),
            0,
        ).label("no_results"),
    ).where(
        or_(Match.team1_id == team_id, Match.team2_id == team_id),
        Match.status.in_(["completed", "no_result", "abandoned"]),
    )

    rec = db.execute(record_stmt).one()
    summary = TeamSummary.model_validate(team)
    return TeamDetail(
        **summary.model_dump(),
        record=TeamRecordSummary(
            matches_played=int(rec.matches_played or 0),
            wins=int(rec.wins or 0),
            losses=int(rec.losses or 0),
            no_results=int(rec.no_results or 0),
        ),
    )


def list_players(
    db: Session,
    *,
    role: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[PlayerSummary]:
    """Return a paginated, filterable player directory."""
    stmt = select(Player)
    count_stmt = select(func.count(Player.player_id))

    if role:
        stmt = stmt.where(Player.playing_role == role)
        count_stmt = count_stmt.where(Player.playing_role == role)
    if search:
        pattern = f"%{search.strip().lower()}%"
        cond = func.lower(Player.full_name).like(pattern)
        stmt = stmt.where(cond)
        count_stmt = count_stmt.where(cond)

    total_items = int(db.execute(count_stmt).scalar_one())
    total_pages = max(1, math.ceil(total_items / page_size)) if total_items > 0 else 0
    offset = (page - 1) * page_size

    rows = (
        db.execute(stmt.order_by(Player.full_name.asc()).offset(offset).limit(page_size))
        .scalars()
        .all()
    )
    return PaginatedResponse[PlayerSummary](
        items=[PlayerSummary.model_validate(row) for row in rows],
        meta=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )
