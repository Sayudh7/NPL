"""Pydantic schemas for Admin Dashboard CRUD and operational management."""

from datetime import date, datetime

from pydantic import BaseModel, EmailStr, Field


class AdminDashboardSummary(BaseModel):
    """Summary KPI cards for the Admin Dashboard."""

    seasons_count: int
    teams_count: int
    players_count: int
    venues_count: int
    matches_scheduled: int
    matches_live: int
    matches_completed: int
    users_count: int
    announcements_count: int


class SeasonCreate(BaseModel):
    name: str = Field(..., min_length=3, max_length=100)
    year: int = Field(..., ge=2020, le=2100)
    start_date: date
    end_date: date
    default_overs: int = Field(default=20, ge=1, le=50)
    points_for_win: int = Field(default=2, ge=0, le=10)
    points_for_tie: int = Field(default=1, ge=0, le=10)
    points_for_no_result: int = Field(default=1, ge=0, le=10)
    status: str = Field(default="upcoming", pattern="^(upcoming|ongoing|completed)$")


class SeasonUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=3, max_length=100)
    start_date: date | None = None
    end_date: date | None = None
    status: str | None = Field(default=None, pattern="^(upcoming|ongoing|completed)$")
    champion_team_id: int | None = None


class VenueCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=150)
    city: str = Field(..., min_length=2, max_length=100)
    country: str = Field(default="Nepal", min_length=2, max_length=80)
    capacity: int | None = Field(default=None, gt=0)
    pitch_type: str | None = Field(default=None, max_length=50)
    timezone: str = Field(default="Asia/Kathmandu", max_length=64)


class TeamCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=100)
    short_name: str = Field(..., min_length=2, max_length=10)
    city: str = Field(..., min_length=2, max_length=100)
    logo_url: str | None = None
    primary_color: str | None = Field(default=None, pattern="^#[0-9A-Fa-f]{6}$")
    secondary_color: str | None = Field(default=None, pattern="^#[0-9A-Fa-f]{6}$")
    description: str | None = None
    founded_year: int | None = Field(default=None, ge=1900, le=2100)


class TeamUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    short_name: str | None = Field(default=None, min_length=2, max_length=10)
    city: str | None = Field(default=None, min_length=2, max_length=100)
    logo_url: str | None = None
    primary_color: str | None = Field(default=None, pattern="^#[0-9A-Fa-f]{6}$")
    secondary_color: str | None = Field(default=None, pattern="^#[0-9A-Fa-f]{6}$")
    description: str | None = None
    is_active: bool | None = None


class SeasonTeamCreate(BaseModel):
    team_id: int
    season_display_name: str | None = Field(default=None, max_length=100)
    captain_player_id: int | None = None
    head_coach: str | None = Field(default=None, max_length=100)
    home_venue_id: int | None = None


class SeasonTeamOut(BaseModel):
    season_team_id: int
    season_id: int
    team_id: int
    season_display_name: str
    captain_player_id: int | None = None
    head_coach: str | None = None


class PlayerCreate(BaseModel):
    full_name: str = Field(..., min_length=2, max_length=120)
    short_name: str | None = Field(default=None, max_length=60)
    date_of_birth: date | None = None
    nationality: str = Field(default="Nepal", min_length=2, max_length=80)
    playing_role: str = Field(..., pattern="^(batter|bowler|all_rounder|wicketkeeper_batter)$")
    batting_style: str | None = Field(default=None, pattern="^(right_hand|left_hand)$")
    bowling_style: str | None = Field(default=None, max_length=40)
    photo_url: str | None = None
    bio: str | None = None


class PlayerUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    short_name: str | None = Field(default=None, max_length=60)
    date_of_birth: date | None = None
    nationality: str | None = Field(default=None, min_length=2, max_length=80)
    playing_role: str | None = Field(
        default=None, pattern="^(batter|bowler|all_rounder|wicketkeeper_batter)$"
    )
    batting_style: str | None = Field(default=None, pattern="^(right_hand|left_hand)$")
    bowling_style: str | None = Field(default=None, max_length=40)
    photo_url: str | None = None
    bio: str | None = None


class SquadRegisterRequest(BaseModel):
    player_id: int
    jersey_number: int | None = Field(default=None, ge=0, le=999)
    acquisition_type: str = Field(
        default="auction",
        pattern="^(marquee|retained|auction|overseas|replacement|draft)$",
    )
    is_overseas: bool = False


class MatchCreate(BaseModel):
    season_id: int
    match_number: int = Field(..., ge=1)
    stage: str = Field(
        default="league",
        pattern="^(league|qualifier_1|eliminator|qualifier_2|final|warm_up)$",
    )
    venue_id: int
    team1_id: int
    team2_id: int
    scheduled_start_utc: datetime
    scheduled_overs: int = Field(default=20, ge=1, le=50)


class MatchUpdate(BaseModel):
    venue_id: int | None = None
    scheduled_start_utc: datetime | None = None
    scheduled_overs: int | None = Field(default=None, ge=1, le=50)
    stage: str | None = Field(
        default=None,
        pattern="^(league|qualifier_1|eliminator|qualifier_2|final|warm_up)$",
    )
    status: str | None = Field(
        default=None,
        pattern="^(scheduled|toss|live|innings_break|completed|no_result|abandoned)$",
    )
    result_summary: str | None = Field(default=None, max_length=255)


class PlayingXIEntry(BaseModel):
    player_id: int
    is_captain: bool = False
    is_wicketkeeper: bool = False
    batting_position: int | None = Field(default=None, ge=1, le=12)


class PlayingXIUpdateRequest(BaseModel):
    team_id: int
    players: list[PlayingXIEntry] = Field(..., min_length=1, max_length=11)


class ScorerAssignRequest(BaseModel):
    user_id: int


class UserCreate(BaseModel):
    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=120)
    role: str = Field(..., pattern="^(admin|scorer)$")


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    is_active: bool | None = None
    role: str | None = Field(default=None, pattern="^(admin|scorer)$")


class AnnouncementCreate(BaseModel):
    season_id: int | None = None
    title: str = Field(..., min_length=4, max_length=200)
    category: str = Field(
        default="announcement",
        pattern="^(news|announcement|match_report|schedule_update)$",
    )
    summary: str | None = None
    content: str = Field(..., min_length=10)
    cover_image_url: str | None = None
    is_published: bool = True
