"""Tournament read schemas: seasons, venues, teams, players."""

from datetime import date

from pydantic import BaseModel, ConfigDict


class VenueOut(BaseModel):
    """Public venue details."""

    model_config = ConfigDict(from_attributes=True)

    venue_id: int
    name: str
    city: str
    country: str
    capacity: int | None = None
    pitch_type: str | None = None
    timezone: str


class TeamSummary(BaseModel):
    """Franchise team card summary."""

    model_config = ConfigDict(from_attributes=True)

    team_id: int
    name: str
    short_name: str
    city: str
    logo_url: str | None = None
    primary_color: str | None = None
    secondary_color: str | None = None
    description: str | None = None
    founded_year: int | None = None
    is_active: bool


class TeamRecordSummary(BaseModel):
    """Database-computed aggregate record for a team."""

    matches_played: int = 0
    wins: int = 0
    losses: int = 0
    no_results: int = 0


class TeamDetail(TeamSummary):
    """Extended team detail payload including computed match record."""

    record: TeamRecordSummary


class SeasonOut(BaseModel):
    """Tournament season summary."""

    model_config = ConfigDict(from_attributes=True)

    season_id: int
    name: str
    year: int
    start_date: date
    end_date: date
    default_overs: int
    points_for_win: int
    points_for_tie: int
    points_for_no_result: int
    status: str
    champion_team_id: int | None = None


class PlayerSummary(BaseModel):
    """Public player directory record."""

    model_config = ConfigDict(from_attributes=True)

    player_id: int
    full_name: str
    short_name: str | None = None
    nationality: str
    playing_role: str
    batting_style: str | None = None
    bowling_style: str | None = None
    photo_url: str | None = None
