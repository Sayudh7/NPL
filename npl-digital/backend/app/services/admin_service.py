"""Admin CRUD business logic with PostgreSQL integrity handling."""

import re
from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import APIError
from app.core.security import hash_password
from app.models.auth import Role, User
from app.models.match import Match, MatchPlayer, MatchScorer
from app.models.provenance import DataSource
from app.models.stats import Announcement
from app.models.tournament import Player, Season, SeasonTeam, Team, TeamSquad, Venue
from app.schemas.admin import (
    AdminDashboardSummary,
    AnnouncementCreate,
    MatchCreate,
    MatchUpdate,
    PlayerCreate,
    PlayerUpdate,
    PlayingXIUpdateRequest,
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
from app.services.auth_service import serialize_user
from app.services.match_service import get_match_detail


def _commit_or_conflict(db: Session, conflict_code: str, conflict_msg: str) -> None:
    """Commit transaction and translate PostgreSQL constraint violations to 409 Conflict."""
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            code=conflict_code,
            message=conflict_msg,
        ) from exc


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "announcement"


def get_admin_dashboard_summary(db: Session) -> AdminDashboardSummary:
    """Compute live KPI counts for the Admin Dashboard."""
    return AdminDashboardSummary(
        seasons_count=int(db.execute(select(func.count(Season.season_id))).scalar_one()),
        teams_count=int(db.execute(select(func.count(Team.team_id))).scalar_one()),
        players_count=int(db.execute(select(func.count(Player.player_id))).scalar_one()),
        venues_count=int(db.execute(select(func.count(Venue.venue_id))).scalar_one()),
        matches_scheduled=int(
            db.execute(
                select(func.count(Match.match_id)).where(Match.status == "scheduled")
            ).scalar_one()
        ),
        matches_live=int(
            db.execute(
                select(func.count(Match.match_id)).where(
                    Match.status.in_(["live", "innings_break", "toss"])
                )
            ).scalar_one()
        ),
        matches_completed=int(
            db.execute(
                select(func.count(Match.match_id)).where(
                    Match.status.in_(["completed", "no_result", "abandoned"])
                )
            ).scalar_one()
        ),
        users_count=int(db.execute(select(func.count(User.user_id))).scalar_one()),
        announcements_count=int(
            db.execute(select(func.count(Announcement.announcement_id))).scalar_one()
        ),
    )


def create_season(db: Session, payload: SeasonCreate) -> SeasonOut:
    if payload.end_date < payload.start_date:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_DATE_RANGE",
            message="Season end_date must be on or after start_date.",
        )
    season = Season(**payload.model_dump())
    db.add(season)
    _commit_or_conflict(
        db,
        "SEASON_CONFLICT",
        "A season with this name or year already exists.",
    )
    db.refresh(season)
    return SeasonOut.model_validate(season)


def update_season(db: Session, season_id: int, payload: SeasonUpdate) -> SeasonOut:
    season = db.execute(select(Season).where(Season.season_id == season_id)).scalar_one_or_none()
    if season is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="SEASON_NOT_FOUND",
            message=f"Season {season_id} not found.",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(season, field, value)
    if season.end_date < season.start_date:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_DATE_RANGE",
            message="Season end_date must be on or after start_date.",
        )
    _commit_or_conflict(db, "SEASON_CONFLICT", "Conflicting season update or invalid champion.")
    db.refresh(season)
    return SeasonOut.model_validate(season)


def create_venue(db: Session, payload: VenueCreate) -> VenueOut:
    venue = Venue(**payload.model_dump())
    db.add(venue)
    _commit_or_conflict(db, "VENUE_CONFLICT", "Venue with this name and city already exists.")
    db.refresh(venue)
    return VenueOut.model_validate(venue)


def create_team(db: Session, payload: TeamCreate) -> TeamSummary:
    team = Team(**payload.model_dump())
    db.add(team)
    _commit_or_conflict(
        db, "TEAM_CONFLICT", "A team with this name or short_name already exists."
    )
    db.refresh(team)
    return TeamSummary.model_validate(team)


def update_team(db: Session, team_id: int, payload: TeamUpdate) -> TeamSummary:
    team = db.execute(select(Team).where(Team.team_id == team_id)).scalar_one_or_none()
    if team is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="TEAM_NOT_FOUND",
            message=f"Team {team_id} not found.",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(team, field, value)
    _commit_or_conflict(db, "TEAM_CONFLICT", "Duplicate team name or short_name.")
    db.refresh(team)
    return TeamSummary.model_validate(team)


def register_season_team(
    db: Session, season_id: int, payload: SeasonTeamCreate
) -> SeasonTeamOut:
    season = db.execute(select(Season).where(Season.season_id == season_id)).scalar_one_or_none()
    if season is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="SEASON_NOT_FOUND",
            message=f"Season {season_id} not found.",
        )
    team = db.execute(select(Team).where(Team.team_id == payload.team_id)).scalar_one_or_none()
    if team is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="TEAM_NOT_FOUND",
            message=f"Team {payload.team_id} not found.",
        )

    st = SeasonTeam(
        season_id=season_id,
        team_id=payload.team_id,
        season_display_name=payload.season_display_name or team.name,
        captain_player_id=payload.captain_player_id,
        head_coach=payload.head_coach,
        home_venue_id=payload.home_venue_id,
    )
    db.add(st)
    _commit_or_conflict(
        db, "SEASON_TEAM_CONFLICT", "This team is already registered for the specified season."
    )
    db.refresh(st)
    return SeasonTeamOut(
        season_team_id=st.season_team_id,
        season_id=st.season_id,
        team_id=st.team_id,
        season_display_name=st.season_display_name,
        captain_player_id=st.captain_player_id,
        head_coach=st.head_coach,
    )


def create_player(db: Session, payload: PlayerCreate) -> PlayerSummary:
    player = Player(**payload.model_dump())
    db.add(player)
    _commit_or_conflict(db, "PLAYER_CONFLICT", "Could not create player record.")
    db.refresh(player)
    return PlayerSummary.model_validate(player)


def update_player(db: Session, player_id: int, payload: PlayerUpdate) -> PlayerSummary:
    player = db.execute(select(Player).where(Player.player_id == player_id)).scalar_one_or_none()
    if player is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PLAYER_NOT_FOUND",
            message=f"Player {player_id} not found.",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(player, field, value)
    _commit_or_conflict(db, "PLAYER_CONFLICT", "Conflicting player update.")
    db.refresh(player)
    return PlayerSummary.model_validate(player)


def add_player_to_squad(
    db: Session, season_team_id: int, payload: SquadRegisterRequest
) -> dict[str, int]:
    st = db.execute(
        select(SeasonTeam).where(SeasonTeam.season_team_id == season_team_id)
    ).scalar_one_or_none()
    if st is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="SEASON_TEAM_NOT_FOUND",
            message=f"Season team {season_team_id} not found.",
        )

    entry = TeamSquad(
        season_team_id=season_team_id,
        player_id=payload.player_id,
        jersey_number=payload.jersey_number,
        acquisition_type=payload.acquisition_type,
        is_overseas=payload.is_overseas,
    )
    db.add(entry)
    _commit_or_conflict(
        db,
        "SQUAD_CONFLICT",
        "Player is already registered in this team's seasonal squad or player does not exist.",
    )
    db.refresh(entry)
    return {
        "squad_id": entry.squad_id,
        "season_team_id": season_team_id,
        "player_id": entry.player_id,
    }


def schedule_match(db: Session, payload: MatchCreate) -> MatchDetail:
    if payload.team1_id == payload.team2_id:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_MATCH_TEAMS",
            message="team1_id and team2_id must be distinct teams.",
        )

    live_source = db.execute(
        select(DataSource).where(DataSource.code == "npl_live")
    ).scalar_one_or_none()
    if live_source is None:
        raise APIError(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="MISSING_DATA_SOURCE",
            message="Required 'npl_live' data source is not seeded.",
        )

    match = Match(
        season_id=payload.season_id,
        match_number=payload.match_number,
        stage=payload.stage,
        venue_id=payload.venue_id,
        team1_id=payload.team1_id,
        team2_id=payload.team2_id,
        scheduled_start_utc=payload.scheduled_start_utc,
        scheduled_overs=payload.scheduled_overs,
        status="scheduled",
        data_source_id=live_source.data_source_id,
        provenance_status="verified",
    )
    db.add(match)
    _commit_or_conflict(
        db,
        "MATCH_CONFLICT",
        "Match number already exists in this season or referenced team/venue/season is invalid.",
    )
    return get_match_detail(db, match.match_id)


def update_match(db: Session, match_id: int, payload: MatchUpdate) -> MatchDetail:
    match = db.execute(select(Match).where(Match.match_id == match_id)).scalar_one_or_none()
    if match is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match {match_id} not found.",
        )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(match, field, value)
    _commit_or_conflict(db, "MATCH_CONFLICT", "Invalid match update.")
    return get_match_detail(db, match_id)


def set_playing_xi(
    db: Session, match_id: int, payload: PlayingXIUpdateRequest
) -> MatchDetail:
    match = db.execute(select(Match).where(Match.match_id == match_id)).scalar_one_or_none()
    if match is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match {match_id} not found.",
        )
    if payload.team_id not in (match.team1_id, match.team2_id):
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="TEAM_NOT_IN_MATCH",
            message="Specified team is not participating in this match.",
        )

    player_ids = [p.player_id for p in payload.players]
    if len(set(player_ids)) != len(player_ids):
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="DUPLICATE_PLAYERS_IN_XI",
            message="Playing XI cannot contain duplicate player IDs.",
        )

    db.execute(
        delete(MatchPlayer).where(
            MatchPlayer.match_id == match_id,
            MatchPlayer.team_id == payload.team_id,
        )
    )
    for entry in payload.players:
        db.add(
            MatchPlayer(
                match_id=match_id,
                team_id=payload.team_id,
                player_id=entry.player_id,
                is_playing_xi=True,
                is_captain=entry.is_captain,
                is_wicketkeeper=entry.is_wicketkeeper,
                batting_position=entry.batting_position,
            )
        )
    _commit_or_conflict(
        db, "PLAYING_XI_CONFLICT", "One or more player IDs are invalid or already assigned."
    )
    return get_match_detail(db, match_id)


def assign_scorer_to_match(
    db: Session, match_id: int, scorer_user_id: int, assigned_by_id: int
) -> dict[str, int]:
    user = db.execute(
        select(User).options(joinedload(User.role)).where(User.user_id == scorer_user_id)
    ).scalar_one_or_none()
    if user is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="USER_NOT_FOUND",
            message=f"User {scorer_user_id} not found.",
        )
    if user.role.name not in ("scorer", "admin"):
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_SCORER_ROLE",
            message="Assigned user must hold the scorer or admin role.",
        )

    assignment = MatchScorer(
        match_id=match_id,
        user_id=scorer_user_id,
        assigned_by=assigned_by_id,
    )
    db.add(assignment)
    _commit_or_conflict(
        db,
        "SCORER_ASSIGNMENT_CONFLICT",
        "Scorer is already assigned to this match or match does not exist.",
    )
    db.refresh(assignment)
    return {
        "match_scorer_id": assignment.match_scorer_id,
        "match_id": match_id,
        "user_id": scorer_user_id,
    }


def list_users(db: Session) -> list[UserProfile]:
    users = (
        db.execute(select(User).options(joinedload(User.role)).order_by(User.user_id.asc()))
        .scalars()
        .all()
    )
    return [serialize_user(u) for u in users]


def create_user(db: Session, payload: UserCreate) -> UserProfile:
    role = db.execute(select(Role).where(Role.name == payload.role)).scalar_one_or_none()
    if role is None:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_ROLE",
            message=f"Role '{payload.role}' does not exist.",
        )
    user = User(
        role_id=role.role_id,
        username=payload.username,
        email=str(payload.email),
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        is_active=True,
    )
    db.add(user)
    _commit_or_conflict(
        db, "USER_CONFLICT", "Username or email is already registered."
    )
    db.refresh(user)
    user.role = role
    return serialize_user(user)


def update_user(db: Session, user_id: int, payload: UserUpdate) -> UserProfile:
    user = db.execute(
        select(User).options(joinedload(User.role)).where(User.user_id == user_id)
    ).scalar_one_or_none()
    if user is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="USER_NOT_FOUND",
            message=f"User {user_id} not found.",
        )
    if payload.full_name is not None:
        user.full_name = payload.full_name
    if payload.is_active is not None:
        user.is_active = payload.is_active
    if payload.role is not None:
        role = db.execute(select(Role).where(Role.name == payload.role)).scalar_one()
        user.role_id = role.role_id
        user.role = role
    _commit_or_conflict(db, "USER_CONFLICT", "Could not update user.")
    db.refresh(user)
    return serialize_user(user)


def create_announcement(
    db: Session, payload: AnnouncementCreate, author_id: int
) -> AnnouncementOut:
    base_slug = _slugify(payload.title)
    timestamp_suffix = datetime.now(UTC).strftime("%Y%m%d%H%M%S")
    slug = f"{base_slug}-{timestamp_suffix}"

    ann = Announcement(
        season_id=payload.season_id,
        title=payload.title,
        slug=slug,
        category=payload.category,
        summary=payload.summary,
        content=payload.content,
        cover_image_url=payload.cover_image_url,
        is_published=payload.is_published,
        published_at=datetime.now(UTC) if payload.is_published else None,
        author_id=author_id,
    )
    db.add(ann)
    _commit_or_conflict(db, "ANNOUNCEMENT_CONFLICT", "Could not publish announcement.")
    db.refresh(ann)
    return AnnouncementOut.model_validate(ann)
