"""Public read routes for Homepage summary, Match Centre, Player Profiles, and Announcements."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.repositories.scorecard_repo import get_match_commentary, get_match_scorecard
from app.schemas.common import PaginatedResponse
from app.schemas.match import (
    AnnouncementOut,
    HomeSummaryOut,
    MatchDetail,
    MatchSummary,
    PlayerDetail,
)
from app.schemas.scoring import CommentaryItem, ScorecardResponse
from app.services.match_service import (
    get_home_summary,
    get_match_detail,
    get_player_detail,
    list_matches,
    list_public_announcements,
)

router = APIRouter(tags=["Match Centre & Profiles"])


@router.get("/home", response_model=HomeSummaryOut)
def read_home_summary(
    season_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> HomeSummaryOut:
    """Dynamic homepage aggregation backed by PostgreSQL."""
    return get_home_summary(db, season_id=season_id)


@router.get("/matches", response_model=PaginatedResponse[MatchSummary])
def read_matches(
    season_id: int | None = Query(default=None),
    category: str | None = Query(default=None, pattern="^(live|upcoming|completed)$"),
    team_id: int | None = Query(default=None),
    stage: str | None = Query(
        default=None,
        pattern="^(league|qualifier_1|eliminator|qualifier_2|final|warm_up)$",
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> PaginatedResponse[MatchSummary]:
    """Match Centre listing with live, upcoming, and completed categories."""
    return list_matches(
        db,
        season_id=season_id,
        category=category,
        team_id=team_id,
        stage=stage,
        page=page,
        page_size=page_size,
    )


@router.get("/matches/{match_id}", response_model=MatchDetail)
def read_match_detail(match_id: int, db: Session = Depends(get_db)) -> MatchDetail:
    """Detailed match view including toss, venue, Playing XI, officials, and provenance."""
    return get_match_detail(db, match_id=match_id)


@router.get("/matches/{match_id}/scorecard", response_model=ScorecardResponse)
def read_match_scorecard(match_id: int, db: Session = Depends(get_db)) -> ScorecardResponse:
    """Complete live or historical multi-innings scorecard calculated via PostgreSQL CTEs."""
    return get_match_scorecard(db, match_id=match_id)


@router.get("/matches/{match_id}/commentary", response_model=list[CommentaryItem])
def read_match_commentary(
    match_id: int,
    innings_number: int | None = Query(default=None, ge=1),
    over_number: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> list[CommentaryItem]:
    """Reverse-chronological ball-by-ball commentary feed."""
    return get_match_commentary(
        db,
        match_id=match_id,
        innings_number=innings_number,
        over_number=over_number,
        limit=limit,
    )


@router.get("/players/{player_id}", response_model=PlayerDetail)
def read_player_detail(
    player_id: int,
    season_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> PlayerDetail:
    """Player profile with career/season DB-computed statistics and franchise history."""
    return get_player_detail(db, player_id=player_id, season_id=season_id)


@router.get("/announcements", response_model=PaginatedResponse[AnnouncementOut])
def read_announcements(
    season_id: int | None = Query(default=None),
    category: str | None = Query(
        default=None, pattern="^(news|announcement|match_report|schedule_update)$"
    ),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=50),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AnnouncementOut]:
    """Published tournament announcements and news updates."""
    return list_public_announcements(
        db, season_id=season_id, category=category, page=page, page_size=page_size
    )
