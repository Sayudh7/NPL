"""Pydantic v2 schemas for Ball-by-Ball Scoring, Scorecards, Commentary, and Audit Logs."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class TossRequest(BaseModel):
    toss_winner_team_id: int
    toss_decision: str = Field(..., pattern="^(bat|bowl)$")


class StartInningsRequest(BaseModel):
    batting_team_id: int
    bowling_team_id: int
    striker_id: int
    non_striker_id: int
    bowler_id: int
    is_super_over: bool = False
    max_legal_balls: int | None = Field(default=None, ge=6, le=300)
    target_runs: int | None = Field(default=None, gt=0)


class ExtraPayload(BaseModel):
    extra_type: str = Field(..., pattern="^(wide|no_ball|bye|leg_bye|penalty)$")
    runs: int = Field(..., gt=0, le=20)


class WicketPayload(BaseModel):
    dismissed_player_id: int
    dismissal_type: str = Field(
        ...,
        pattern=(
            "^(bowled|caught|caught_and_bowled|lbw|run_out|stumped|hit_wicket|"
            "retired_out|retired_hurt|obstructing_the_field|hit_the_ball_twice|timed_out)$"
        ),
    )
    fielder1_player_id: int | None = None
    fielder2_player_id: int | None = None


class RecordDeliveryRequest(BaseModel):
    innings_id: int
    striker_id: int
    non_striker_id: int
    bowler_id: int
    batter_runs: int = Field(default=0, ge=0, le=12)
    is_boundary_four: bool = False
    is_boundary_six: bool = False
    extras: list[ExtraPayload] = Field(default_factory=list)
    wicket: WicketPayload | None = None
    event_type: str = Field(default="delivery", pattern="^(delivery|penalty)$")
    next_batter_id: int | None = None
    next_striker_id: int | None = None
    commentary: str | None = Field(default=None, max_length=1000)


class CorrectDeliveryRequest(BaseModel):
    batter_runs: int = Field(default=0, ge=0, le=12)
    is_boundary_four: bool = False
    is_boundary_six: bool = False
    extras: list[ExtraPayload] = Field(default_factory=list)
    wicket: WicketPayload | None = None
    commentary: str | None = Field(default=None, max_length=1000)
    reason: str = Field(..., min_length=3, max_length=500)


class VoidDeliveryRequest(BaseModel):
    reason: str = Field(..., min_length=3, max_length=500)


class DLSRevisionRequest(BaseModel):
    target_runs: int = Field(..., gt=0)
    max_legal_balls: int = Field(..., ge=6, le=300)
    dls_par_score: int | None = Field(default=None, ge=0)


class CompleteInningsRequest(BaseModel):
    completion_reason: str = Field(
        default="overs_completed",
        pattern="^(all_out|overs_completed|target_chased|abandoned|forfeited)$",
    )


class CompleteMatchRequest(BaseModel):
    result_type: str | None = Field(
        default=None,
        pattern="^(normal|dls|super_over|tie|no_result|abandoned)$",
    )
    winner_team_id: int | None = None
    player_of_match_id: int | None = None
    result_summary: str | None = Field(default=None, max_length=255)


class DeliveryActionResponse(BaseModel):
    """Returned after recording, correcting, or voiding a delivery."""

    delivery_id: int
    innings_id: int
    innings_sequence: int
    over_number: int
    ball_in_over: int
    legal_ball_in_over: int | None = None
    total_runs: int
    is_legal_delivery: bool
    over_completed: bool
    innings_completed: bool
    completion_reason: str | None = None
    innings_total_runs: int
    innings_total_wickets: int
    innings_overs_display: str
    next_striker_id: int | None = None
    next_non_striker_id: int | None = None
    next_bowler_id: int | None = None
    state_version: int
    idempotent_replay: bool = False


class AuditLogOut(BaseModel):
    audit_id: int
    delivery_id: int
    innings_id: int
    action: str
    previous_state: dict[str, Any] | None = None
    new_state: dict[str, Any] | None = None
    reason: str | None = None
    performed_by: int
    performed_by_username: str
    performed_at: datetime


# --- Full Scorecard & Commentary Schemas ---


class BattingScorecardRow(BaseModel):
    player_id: int
    full_name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    strike_rate: float
    dismissal_text: str
    is_out: bool


class BowlingScorecardRow(BaseModel):
    player_id: int
    full_name: str
    overs: str
    legal_balls: int
    maidens: int
    runs: int
    wickets: int
    economy: float
    wides: int
    no_balls: int


class ExtrasBreakdown(BaseModel):
    total: int = 0
    wides: int = 0
    no_balls: int = 0
    byes: int = 0
    leg_byes: int = 0
    penalty: int = 0


class FallOfWicketRow(BaseModel):
    wicket_number: int
    player_id: int
    player_name: str
    dismissal_type: str
    score: int
    overs: str


class InningsScorecardOut(BaseModel):
    innings_id: int
    innings_number: int
    is_super_over: bool
    batting_team_id: int
    batting_team_name: str
    batting_team_short_name: str
    bowling_team_id: int
    bowling_team_name: str
    status: str
    completion_reason: str | None = None
    total_runs: int
    total_wickets: int
    legal_balls_bowled: int
    max_legal_balls: int
    overs: str
    run_rate: float
    target_runs: int | None = None
    is_dls_revised: bool = False
    extras: ExtrasBreakdown
    batting: list[BattingScorecardRow]
    bowling: list[BowlingScorecardRow]
    fall_of_wickets: list[FallOfWicketRow]


class LiveBatterSummary(BaseModel):
    player_id: int
    full_name: str
    runs: int
    balls: int
    fours: int
    sixes: int
    strike_rate: float


class LiveBowlerSummary(BaseModel):
    player_id: int
    full_name: str
    overs: str
    maidens: int
    runs: int
    wickets: int
    economy: float


class LiveMatchStateOut(BaseModel):
    innings_id: int
    innings_number: int
    is_super_over: bool
    batting_team_id: int
    batting_team_name: str
    batting_team_short_name: str
    bowling_team_id: int
    bowling_team_name: str
    score: int
    wickets: int
    overs: str
    legal_balls: int
    max_legal_balls: int
    target: int | None = None
    current_run_rate: float
    required_run_rate: float | None = None
    runs_needed: int | None = None
    balls_remaining: int
    striker: LiveBatterSummary | None = None
    non_striker: LiveBatterSummary | None = None
    current_bowler: LiveBowlerSummary | None = None
    partnership_runs: int
    partnership_balls: int
    recent_deliveries: list[str]
    state_version: int


class ScorecardResponse(BaseModel):
    match_id: int
    season_name: str
    match_number: int
    stage: str
    status: str
    result_summary: str | None = None
    provenance_status: str
    live_state: LiveMatchStateOut | None = None
    innings: list[InningsScorecardOut]


class CommentaryItem(BaseModel):
    delivery_id: int
    innings_id: int
    innings_number: int
    innings_sequence: int
    over_number: int
    ball_in_over: int
    legal_ball_in_over: int | None = None
    ball_display: str
    striker_name: str
    bowler_name: str
    batter_runs: int
    extra_runs: int
    total_runs: int
    badge: str
    is_wicket: bool
    is_four: bool
    is_six: bool
    commentary: str
