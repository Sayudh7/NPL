"""Pydantic v2 schemas for Points Table, NRR, Statistics Leaderboards, H2H, and Charts."""

from pydantic import BaseModel


class StandingsRow(BaseModel):
    position: int
    team_id: int
    team_name: str
    short_name: str
    primary_color: str | None = None
    played: int
    wins: int
    losses: int
    no_results: int
    points: int
    net_run_rate: float
    for_display: str
    against_display: str
    recent_form: list[str] = []


class StandingsResponse(BaseModel):
    season_id: int
    season_name: str
    season_year: int
    standings: list[StandingsRow]


class BattingLeaderRow(BaseModel):
    rank: int
    player_id: int
    full_name: str
    team_short_name: str | None = None
    matches: int
    innings: int
    runs: int
    balls_faced: int
    highest_score: int
    average: float
    strike_rate: float
    fours: int
    sixes: int
    fifties: int
    hundreds: int


class BowlingLeaderRow(BaseModel):
    rank: int
    player_id: int
    full_name: str
    team_short_name: str | None = None
    matches: int
    overs: str
    legal_balls: int
    maidens: int
    runs_conceded: int
    wickets: int
    best_figures: str
    average: float
    economy: float
    strike_rate: float


class TeamScoreRecord(BaseModel):
    match_id: int
    season_name: str
    team_id: int
    team_name: str
    short_name: str
    opponent_short_name: str
    runs: int
    wickets: int
    overs: str


class TeamWinSummary(BaseModel):
    team_id: int
    team_name: str
    short_name: str
    primary_color: str | None = None
    played: int
    wins: int
    losses: int
    no_results: int
    win_percentage: float
    highest_score: int
    lowest_score: int


class TeamStatisticsResponse(BaseModel):
    season_id: int | None = None
    team_summaries: list[TeamWinSummary]
    highest_totals: list[TeamScoreRecord]
    lowest_totals: list[TeamScoreRecord]


class HeadToHeadMatchItem(BaseModel):
    match_id: int
    season_name: str
    match_number: int
    stage: str
    winner_team_id: int | None = None
    result_summary: str | None = None
    scheduled_date: str


class HeadToHeadResponse(BaseModel):
    team1_id: int
    team1_name: str
    team1_short_name: str
    team2_id: int
    team2_name: str
    team2_short_name: str
    total_matches: int
    team1_wins: int
    team2_wins: int
    no_results: int
    matches: list[HeadToHeadMatchItem]


class OverProgressionPoint(BaseModel):
    over_number: int
    runs_in_over: int
    cumulative_runs: int
    wickets_in_over: int
    cumulative_wickets: int


class InningsChartSeries(BaseModel):
    innings_id: int
    innings_number: int
    batting_team_id: int
    batting_team_name: str
    batting_team_short_name: str
    primary_color: str | None = None
    overs: list[OverProgressionPoint]
    run_breakdown: dict[str, int]


class MatchChartsResponse(BaseModel):
    match_id: int
    innings_series: list[InningsChartSeries]
