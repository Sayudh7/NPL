"""Administrator-only CRUD endpoints protected by `require_admin` RBAC dependency."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.dependencies import require_admin
from app.database.session import get_db
from app.models.auth import User
from app.schemas.admin import (
    AdminDashboardSummary,
    AnnouncementCreate,
    MatchCreate,
    MatchUpdate,
    PlayerCreate,
    PlayerUpdate,
    PlayingXIUpdateRequest,
    ScorerAssignRequest,
    SeasonCreate,
    SeasonTeamCreate,
    SeasonTeamOut,
    SeasonUpdate,
    SquadRegisterRequest,
    TeamCreate,
    TeamUpdate,
    UserCreate,
    UserUpdate,
    VenueCreate,
)
from app.schemas.auth import UserProfile
from app.schemas.match import AnnouncementOut, MatchDetail
from app.schemas.tournament import PlayerSummary, SeasonOut, TeamSummary, VenueOut
from app.services import admin_service

router = APIRouter(
    prefix="/admin",
    tags=["Admin Management"],
    dependencies=[Depends(require_admin)],
)


@router.get("/dashboard/summary", response_model=AdminDashboardSummary)
def dashboard_summary(db: Session = Depends(get_db)) -> AdminDashboardSummary:
    return admin_service.get_admin_dashboard_summary(db)


@router.post("/seasons", response_model=SeasonOut, status_code=status.HTTP_201_CREATED)
def admin_create_season(payload: SeasonCreate, db: Session = Depends(get_db)) -> SeasonOut:
    return admin_service.create_season(db, payload)


@router.put("/seasons/{season_id}", response_model=SeasonOut)
def admin_update_season(
    season_id: int, payload: SeasonUpdate, db: Session = Depends(get_db)
) -> SeasonOut:
    return admin_service.update_season(db, season_id, payload)


@router.post("/venues", response_model=VenueOut, status_code=status.HTTP_201_CREATED)
def admin_create_venue(payload: VenueCreate, db: Session = Depends(get_db)) -> VenueOut:
    return admin_service.create_venue(db, payload)


@router.post("/teams", response_model=TeamSummary, status_code=status.HTTP_201_CREATED)
def admin_create_team(payload: TeamCreate, db: Session = Depends(get_db)) -> TeamSummary:
    return admin_service.create_team(db, payload)


@router.put("/teams/{team_id}", response_model=TeamSummary)
def admin_update_team(
    team_id: int, payload: TeamUpdate, db: Session = Depends(get_db)
) -> TeamSummary:
    return admin_service.update_team(db, team_id, payload)


@router.post(
    "/seasons/{season_id}/teams",
    response_model=SeasonTeamOut,
    status_code=status.HTTP_201_CREATED,
)
def admin_register_season_team(
    season_id: int, payload: SeasonTeamCreate, db: Session = Depends(get_db)
) -> SeasonTeamOut:
    return admin_service.register_season_team(db, season_id, payload)


@router.post("/players", response_model=PlayerSummary, status_code=status.HTTP_201_CREATED)
def admin_create_player(payload: PlayerCreate, db: Session = Depends(get_db)) -> PlayerSummary:
    return admin_service.create_player(db, payload)


@router.put("/players/{player_id}", response_model=PlayerSummary)
def admin_update_player(
    player_id: int, payload: PlayerUpdate, db: Session = Depends(get_db)
) -> PlayerSummary:
    return admin_service.update_player(db, player_id, payload)


@router.post(
    "/season-teams/{season_team_id}/squads",
    status_code=status.HTTP_201_CREATED,
)
def admin_add_squad_player(
    season_team_id: int, payload: SquadRegisterRequest, db: Session = Depends(get_db)
) -> dict[str, int]:
    return admin_service.add_player_to_squad(db, season_team_id, payload)


@router.post("/matches", response_model=MatchDetail, status_code=status.HTTP_201_CREATED)
def admin_schedule_match(payload: MatchCreate, db: Session = Depends(get_db)) -> MatchDetail:
    return admin_service.schedule_match(db, payload)


@router.put("/matches/{match_id}", response_model=MatchDetail)
def admin_update_match(
    match_id: int, payload: MatchUpdate, db: Session = Depends(get_db)
) -> MatchDetail:
    return admin_service.update_match(db, match_id, payload)


@router.put("/matches/{match_id}/playing-xi", response_model=MatchDetail)
def admin_set_playing_xi(
    match_id: int, payload: PlayingXIUpdateRequest, db: Session = Depends(get_db)
) -> MatchDetail:
    return admin_service.set_playing_xi(db, match_id, payload)


@router.post("/matches/{match_id}/scorers", status_code=status.HTTP_201_CREATED)
def admin_assign_scorer(
    match_id: int,
    payload: ScorerAssignRequest,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return admin_service.assign_scorer_to_match(
        db, match_id=match_id, scorer_user_id=payload.user_id, assigned_by_id=current_admin.user_id
    )


@router.get("/users", response_model=list[UserProfile])
def admin_list_users(db: Session = Depends(get_db)) -> list[UserProfile]:
    return admin_service.list_users(db)


@router.post("/users", response_model=UserProfile, status_code=status.HTTP_201_CREATED)
def admin_create_user(payload: UserCreate, db: Session = Depends(get_db)) -> UserProfile:
    return admin_service.create_user(db, payload)


@router.put("/users/{user_id}", response_model=UserProfile)
def admin_update_user(
    user_id: int, payload: UserUpdate, db: Session = Depends(get_db)
) -> UserProfile:
    return admin_service.update_user(db, user_id, payload)


@router.post(
    "/announcements",
    response_model=AnnouncementOut,
    status_code=status.HTTP_201_CREATED,
)
def admin_create_announcement(
    payload: AnnouncementCreate,
    current_admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> AnnouncementOut:
    return admin_service.create_announcement(db, payload, author_id=current_admin.user_id)
