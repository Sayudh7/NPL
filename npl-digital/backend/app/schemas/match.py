"""Schemas for Match Centre, Player Profiles, Team Squads, Announcements, and Homepage."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from app.schemas.tournament import SeasonOut, TeamRecordSummary, TeamSummary, VenueOut


class PlayerCareerStats(BaseModel):
    """Database-calculated aggregate batting and bowling statistics for a player."""

    matches_played: int = 0
    innings_batted: int = 0
    runs: int = 0
    balls_faced: int = 0
    highest_score: int = 0
    fours: int = 0
    sixes: int = 0
    fifties: int = 0
    hundreds: int = 0
    batting_average: float = 0.0
    strike_rate: float = 0.0
    balls_bowled: int = 0
    overs_bowled: str = "0.0"
    runs_conceded: int = 0
    wickets: int = 0
    maidens: int = 0
    bowling_economy: float = 0.0
    best_bowling_figures: str = "-"


class PlayerTeamHistoryItem(BaseModel):
    """Season-by-season franchise association for a player."""

    season_id: int
    season_name: str
    season_year: int
    team_id: int
    team_name: str
    team_short_name: str
    jersey_number: int | None = None
    acquisition_type: str


class PlayerDetail(BaseModel):
    """Full player profile including DB-calculated statistics and team history."""

    model_config = ConfigDict(from_attributes=True)

    player_id: int
    full_name: str
    short_name: str | None = None
    date_of_birth: date | None = None
    nationality: str
    playing_role: str
    batting_style: str | None = None
    bowling_style: str | None = None
    photo_url: str | None = None
    bio: str | None = None
    current_team: TeamSummary | None = None
    stats: PlayerCareerStats
    team_history: list[PlayerTeamHistoryItem] = []


class SquadMemberOut(BaseModel):
    """Player entry inside a team's seasonal squad."""

    squad_id: int
    player_id: int
    full_name: str
    nationality: str
    playing_role: str
    batting_style: str | None = None
    bowling_style: str | None = None
    jersey_number: int | None = None
    acquisition_type: str
    is_overseas: bool
    is_captain: bool = False


class TeamFullDetail(TeamSummary):
    """Extended franchise team page payload including record, captain, and seasonal squad."""

    record: TeamRecordSummary
    season_id: int | None = None
    season_name: str | None = None
    captain_name: str | None = None
    head_coach: str | None = None
    squad: list[SquadMemberOut] = []


class MatchTeamBrief(BaseModel):
    """Compact team badge info embedded in match cards."""

    model_config = ConfigDict(from_attributes=True)

    team_id: int
    name: str
    short_name: str
    primary_color: str | None = None
    secondary_color: str | None = None


class InningsBrief(BaseModel):
    """Compact innings scoreline shown on match cards and headers."""

    innings_id: int
    innings_number: int
    is_super_over: bool
    batting_team_id: int
    total_runs: int
    total_wickets: int
    legal_balls_bowled: int
    overs_display: str
    status: str


class MatchSummary(BaseModel):
    """Match Centre list item."""

    match_id: int
    season_id: int
    season_name: str
    match_number: int
    stage: str
    status: str
    scheduled_start_utc: datetime
    scheduled_overs: int
    venue: VenueOut
    team1: MatchTeamBrief
    team2: MatchTeamBrief
    toss_winner_team_id: int | None = None
    toss_decision: str | None = None
    winner_team_id: int | None = None
    result_type: str | None = None
    result_summary: str | None = None
    provenance_status: str
    innings_scores: list[InningsBrief] = []


class PlayingXIPlayerOut(BaseModel):
    """Declared Playing XI member for a match."""

    player_id: int
    team_id: int
    full_name: str
    playing_role: str
    is_captain: bool
    is_wicketkeeper: bool
    batting_position: int | None = None
    is_substitute: bool


class MatchOfficialOut(BaseModel):
    """Umpire or referee assigned to a match."""

    official_id: int
    full_name: str
    role: str


class MatchDetail(MatchSummary):
    """Complete Match Details page payload."""

    player_of_match_id: int | None = None
    player_of_match_name: str | None = None
    data_source_name: str
    team1_playing_xi: list[PlayingXIPlayerOut] = []
    team2_playing_xi: list[PlayingXIPlayerOut] = []
    officials: list[MatchOfficialOut] = []


class AnnouncementOut(BaseModel):
    """Public tournament announcement or news post."""

    model_config = ConfigDict(from_attributes=True)

    announcement_id: int
    season_id: int | None = None
    title: str
    slug: str
    category: str
    summary: str | None = None
    content: str
    cover_image_url: str | None = None
    published_at: datetime | None = None
    created_at: datetime


class HomeSummaryOut(BaseModel):
    """Aggregated dynamic payload for the NPL Digital Homepage."""

    active_season: SeasonOut | None = None
    live_matches: list[MatchSummary] = []
    upcoming_matches: list[MatchSummary] = []
    recent_results: list[MatchSummary] = []
    teams: list[TeamSummary] = []
    announcements: list[AnnouncementOut] = []
    counts: dict[str, int]
