"""Pure-Python MCC T20 Cricket Scoring Rules Engine.

Completely decoupled from HTTP and database I/O so every cricket law and edge case
can be exhaustively unit-tested and deterministically replayed during corrections.
"""

from __future__ import annotations

from dataclasses import dataclass, field


class ScoringRuleError(ValueError):
    """Raised when a proposed delivery violates MCC T20 Laws or innings state."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


VALID_EXTRA_TYPES = {"wide", "no_ball", "bye", "leg_bye", "penalty"}
BOWLER_CHARGED_EXTRAS = {"wide", "no_ball"}

VALID_DISMISSAL_TYPES = {
    "bowled",
    "caught",
    "caught_and_bowled",
    "lbw",
    "run_out",
    "stumped",
    "hit_wicket",
    "retired_out",
    "retired_hurt",
    "obstructing_the_field",
    "hit_the_ball_twice",
    "timed_out",
}

NON_BOWLER_DISMISSALS = {
    "run_out",
    "retired_out",
    "retired_hurt",
    "obstructing_the_field",
    "hit_the_ball_twice",
    "timed_out",
}

# MCC Law 22.9 & 21.18: Dismissals permitted off a Wide or No-Ball
WIDE_ALLOWED_DISMISSALS = {
    "stumped",
    "run_out",
    "hit_wicket",
    "obstructing_the_field",
    "retired_out",
    "retired_hurt",
}

NO_BALL_ALLOWED_DISMISSALS = {
    "run_out",
    "obstructing_the_field",
    "hit_the_ball_twice",
    "retired_out",
    "retired_hurt",
}


@dataclass(frozen=True)
class ExtraInput:
    extra_type: str
    runs: int


@dataclass(frozen=True)
class WicketInput:
    dismissed_player_id: int
    dismissal_type: str
    fielder1_player_id: int | None = None
    fielder2_player_id: int | None = None


@dataclass(frozen=True)
class DeliveryInput:
    striker_id: int
    non_striker_id: int
    bowler_id: int
    batter_runs: int = 0
    is_boundary_four: bool = False
    is_boundary_six: bool = False
    extras: tuple[ExtraInput, ...] = ()
    wicket: WicketInput | None = None
    event_type: str = "delivery"
    next_batter_id: int | None = None
    next_striker_id: int | None = None


@dataclass(frozen=True)
class ComputedExtra:
    extra_type: str
    runs: int
    charged_to_bowler: bool


@dataclass(frozen=True)
class ComputedWicket:
    dismissed_player_id: int
    dismissal_type: str
    bowler_id: int | None
    fielder1_player_id: int | None
    fielder2_player_id: int | None
    credited_to_bowler: bool
    counts_as_team_wicket: bool
    wicket_number: int | None
    team_score_at_fall: int
    legal_balls_at_fall: int


@dataclass(frozen=True)
class InningsSnapshot:
    """Minimal state of an innings before a delivery is evaluated."""

    total_runs: int = 0
    total_wickets: int = 0
    legal_balls_bowled: int = 0
    max_legal_balls: int = 120
    is_super_over: bool = False
    target_runs: int | None = None
    current_over_number: int = 1
    current_over_ball_count: int = 0
    current_over_legal_balls: int = 0
    current_over_bowler_id: int | None = None
    previous_over_bowler_id: int | None = None
    dismissed_player_ids: frozenset[int] = field(default_factory=frozenset)


@dataclass(frozen=True)
class EvaluatedDelivery:
    """Validated, MCC-compliant outcome of a single delivery ready for DB persistence."""

    over_number: int
    ball_in_over: int
    legal_ball_in_over: int | None
    batter_runs: int
    extra_runs: int
    total_runs: int
    bowler_conceded_runs: int
    is_legal_delivery: bool
    counts_as_ball_faced: bool
    is_boundary_four: bool
    is_boundary_six: bool
    extras: tuple[ComputedExtra, ...]
    wicket: ComputedWicket | None
    new_total_runs: int
    new_total_wickets: int
    new_legal_balls_bowled: int
    over_completed: bool
    innings_completed: bool
    completion_reason: str | None
    next_striker_id: int | None
    next_non_striker_id: int | None
    next_bowler_id: int | None


def max_wickets_for_innings(is_super_over: bool) -> int:
    """Standard T20 innings ends at 10 wickets; Super Over ends at 2 wickets."""
    return 2 if is_super_over else 10


def evaluate_delivery(state: InningsSnapshot, dlv: DeliveryInput) -> EvaluatedDelivery:
    """Validate and compute the exact MCC T20 outcome of a ball-by-ball delivery."""
    max_wickets = max_wickets_for_innings(state.is_super_over)

    # 0. Pre-delivery innings status checks
    if state.total_wickets >= max_wickets:
        raise ScoringRuleError("INNINGS_ALREADY_ALL_OUT", "Innings is already all out.")
    if state.legal_balls_bowled >= state.max_legal_balls:
        raise ScoringRuleError(
            "INNINGS_OVERS_COMPLETED", "Innings has already completed its overs quota."
        )
    if state.target_runs is not None and state.total_runs >= state.target_runs:
        raise ScoringRuleError("TARGET_ALREADY_CHASED", "Target has already been achieved.")

    # 1. Player identity checks
    if dlv.striker_id == dlv.non_striker_id:
        raise ScoringRuleError("IDENTICAL_BATTERS", "Striker and non-striker must be different.")
    if dlv.bowler_id in (dlv.striker_id, dlv.non_striker_id):
        raise ScoringRuleError("BOWLER_IS_BATTER", "Bowler cannot be one of the active batters.")
    if dlv.striker_id in state.dismissed_player_ids:
        raise ScoringRuleError("BATTER_ALREADY_OUT", "Striker has already been dismissed.")
    if dlv.non_striker_id in state.dismissed_player_ids:
        raise ScoringRuleError("BATTER_ALREADY_OUT", "Non-striker has already been dismissed.")

    # 2. Bowler continuity rules (cannot bowl two consecutive overs; mid-over bowler continuity)
    if state.current_over_legal_balls == 0 and state.current_over_ball_count == 0:
        if state.previous_over_bowler_id is not None and (
            dlv.bowler_id == state.previous_over_bowler_id
        ):
            raise ScoringRuleError(
                "CONSECUTIVE_OVER_BOWLER",
                "A bowler cannot bowl two consecutive overs in the same innings.",
            )

    # 3. Validate runs & boundary flags
    if dlv.batter_runs < 0:
        raise ScoringRuleError("NEGATIVE_RUNS", "Batter runs cannot be negative.")
    if dlv.is_boundary_four and dlv.is_boundary_six:
        raise ScoringRuleError(
            "CONFLICTING_BOUNDARY", "A delivery cannot be both a four and a six."
        )
    if dlv.is_boundary_four and dlv.batter_runs < 4:
        raise ScoringRuleError(
            "INVALID_FOUR_FLAG", "is_boundary_four requires at least 4 batter runs."
        )
    if dlv.is_boundary_six and dlv.batter_runs < 6:
        raise ScoringRuleError(
            "INVALID_SIX_FLAG", "is_boundary_six requires at least 6 batter runs."
        )

    # 4. Validate & normalize extras
    seen_types: set[str] = set()
    extras_by_type: dict[str, int] = {}
    computed_extras: list[ComputedExtra] = []

    for ex in dlv.extras:
        if ex.extra_type not in VALID_EXTRA_TYPES:
            raise ScoringRuleError("INVALID_EXTRA_TYPE", f"Unsupported extra: {ex.extra_type}")
        if ex.runs <= 0:
            raise ScoringRuleError("INVALID_EXTRA_RUNS", "Extra runs must be strictly positive.")
        if ex.extra_type in seen_types:
            raise ScoringRuleError(
                "DUPLICATE_EXTRA_TYPE", f"Duplicate extra type '{ex.extra_type}' on one delivery."
            )
        seen_types.add(ex.extra_type)
        extras_by_type[ex.extra_type] = ex.runs
        computed_extras.append(
            ComputedExtra(
                extra_type=ex.extra_type,
                runs=ex.runs,
                charged_to_bowler=ex.extra_type in BOWLER_CHARGED_EXTRAS,
            )
        )

    has_wide = "wide" in extras_by_type
    has_no_ball = "no_ball" in extras_by_type
    has_bye = "bye" in extras_by_type
    has_leg_bye = "leg_bye" in extras_by_type

    # MCC Law checks on illegal combinations
    if has_wide and has_no_ball:
        raise ScoringRuleError(
            "WIDE_AND_NO_BALL",
            "A delivery cannot be both a wide and a no-ball (no-ball takes precedence).",
        )
    if has_wide and dlv.batter_runs > 0:
        raise ScoringRuleError("WIDE_WITH_BATTER_RUNS", "Batter runs cannot be scored off a wide.")
    if has_wide and (has_bye or has_leg_bye):
        raise ScoringRuleError(
            "WIDE_WITH_BYES", "Additional runs off a wide are scored as wide extras, not byes."
        )
    if has_bye and has_leg_bye:
        raise ScoringRuleError("BYE_AND_LEG_BYE", "A delivery cannot have both byes and leg-byes.")
    if (has_bye or has_leg_bye) and dlv.batter_runs > 0:
        raise ScoringRuleError(
            "BYES_WITH_BATTER_RUNS",
            "Byes or leg-byes cannot be combined with batter runs on the same delivery.",
        )

    # 5. Legal delivery & batter balls-faced flags
    is_penalty_only = dlv.event_type == "penalty"
    if is_penalty_only:
        is_legal_delivery = False
        counts_as_ball_faced = False
    else:
        is_legal_delivery = not (has_wide or has_no_ball)
        # MCC Law: No-Ball DOES count as ball faced by batter; Wide does NOT
        counts_as_ball_faced = not has_wide

    extra_runs = sum(ce.runs for ce in computed_extras)
    total_runs = dlv.batter_runs + extra_runs
    bowler_conceded_runs = dlv.batter_runs + sum(
        ce.runs for ce in computed_extras if ce.charged_to_bowler
    )

    new_total_runs = state.total_runs + total_runs
    new_legal_balls = state.legal_balls_bowled + (1 if is_legal_delivery else 0)
    over_number = state.current_over_number
    ball_in_over = state.current_over_ball_count + 1
    legal_ball_in_over = (
        (state.current_over_legal_balls + 1) if is_legal_delivery else None
    )

    # 6. Validate & compute wicket
    computed_wicket: ComputedWicket | None = None
    new_total_wickets = state.total_wickets

    if dlv.wicket is not None:
        w = dlv.wicket
        if w.dismissal_type not in VALID_DISMISSAL_TYPES:
            raise ScoringRuleError(
                "INVALID_DISMISSAL_TYPE", f"Unsupported dismissal type: {w.dismissal_type}"
            )
        if w.dismissed_player_id not in (dlv.striker_id, dlv.non_striker_id):
            raise ScoringRuleError(
                "DISMISSED_NOT_AT_CREASE",
                "Dismissed player must be either the striker or non-striker.",
            )
        if (
            w.dismissed_player_id == dlv.non_striker_id
            and w.dismissal_type
            not in ("run_out", "obstructing_the_field", "retired_out", "retired_hurt")
        ):
            raise ScoringRuleError(
                "NON_STRIKER_INVALID_DISMISSAL",
                f"Non-striker cannot be dismissed '{w.dismissal_type}'.",
            )
        if has_wide and w.dismissal_type not in WIDE_ALLOWED_DISMISSALS:
            raise ScoringRuleError(
                "DISMISSAL_NOT_ALLOWED_ON_WIDE",
                f"Dismissal '{w.dismissal_type}' is not allowed on a wide delivery.",
            )
        if has_no_ball and w.dismissal_type not in NO_BALL_ALLOWED_DISMISSALS:
            raise ScoringRuleError(
                "DISMISSAL_NOT_ALLOWED_ON_NO_BALL",
                f"Dismissal '{w.dismissal_type}' is not allowed on a no-ball delivery.",
            )

        counts_as_team_wicket = w.dismissal_type != "retired_hurt"
        credited_to_bowler = w.dismissal_type not in NON_BOWLER_DISMISSALS

        if counts_as_team_wicket:
            new_total_wickets += 1

        computed_wicket = ComputedWicket(
            dismissed_player_id=w.dismissed_player_id,
            dismissal_type=w.dismissal_type,
            bowler_id=dlv.bowler_id if credited_to_bowler else None,
            fielder1_player_id=w.fielder1_player_id,
            fielder2_player_id=w.fielder2_player_id,
            credited_to_bowler=credited_to_bowler,
            counts_as_team_wicket=counts_as_team_wicket,
            wicket_number=new_total_wickets if counts_as_team_wicket else None,
            team_score_at_fall=new_total_runs,
            legal_balls_at_fall=new_legal_balls,
        )

    # 7. Over & Innings completion checks
    over_completed = is_legal_delivery and legal_ball_in_over == 6

    innings_completed = False
    completion_reason: str | None = None
    if state.target_runs is not None and new_total_runs >= state.target_runs:
        innings_completed = True
        completion_reason = "target_chased"
    elif new_total_wickets >= max_wickets:
        innings_completed = True
        completion_reason = "all_out"
    elif new_legal_balls >= state.max_legal_balls:
        innings_completed = True
        completion_reason = "overs_completed"

    # 8. Strike Rotation (MCC Law: running runs + over-end swap + incoming batter)
    if innings_completed:
        next_striker_id = None
        next_non_striker_id = None
        next_bowler_id = None
    else:
        # Running runs exclude the 1-run penalty for wide/no-ball and 5-run penalty extras
        running_runs = dlv.batter_runs
        if has_wide:
            running_runs += max(0, extras_by_type["wide"] - 1)
        if has_bye:
            running_runs += extras_by_type["bye"]
        if has_leg_bye:
            running_runs += extras_by_type["leg_bye"]

        striker_after = dlv.striker_id
        non_striker_after = dlv.non_striker_id

        # Step A: Swap ends on odd running runs
        if running_runs % 2 == 1:
            striker_after, non_striker_after = non_striker_after, striker_after

        # Step B: Replace dismissed batter (if wicket occurred)
        if computed_wicket is not None:
            dismissed_id = computed_wicket.dismissed_player_id
            if dlv.next_batter_id is not None:
                if dlv.next_batter_id in state.dismissed_player_ids or dlv.next_batter_id in (
                    dlv.striker_id,
                    dlv.non_striker_id,
                ):
                    raise ScoringRuleError(
                        "INVALID_NEXT_BATTER",
                        "Incoming batter is already at the crease or already dismissed.",
                    )
                if striker_after == dismissed_id:
                    striker_after = dlv.next_batter_id
                else:
                    non_striker_after = dlv.next_batter_id
            else:
                if striker_after == dismissed_id:
                    striker_after = None
                else:
                    non_striker_after = None

            # Allow scorer to specify exact striker after run-out crossing (MCC Law 18.11)
            if (
                dlv.next_striker_id is not None
                and striker_after is not None
                and non_striker_after is not None
                and dlv.next_striker_id in (striker_after, non_striker_after)
            ):
                if dlv.next_striker_id == non_striker_after:
                    striker_after, non_striker_after = non_striker_after, striker_after

        # Step C: Swap ends on completion of an over (6th legal ball)
        if over_completed:
            striker_after, non_striker_after = non_striker_after, striker_after

        next_striker_id = striker_after
        next_non_striker_id = non_striker_after
        next_bowler_id = None if over_completed else dlv.bowler_id

    return EvaluatedDelivery(
        over_number=over_number,
        ball_in_over=ball_in_over,
        legal_ball_in_over=legal_ball_in_over,
        batter_runs=dlv.batter_runs,
        extra_runs=extra_runs,
        total_runs=total_runs,
        bowler_conceded_runs=bowler_conceded_runs,
        is_legal_delivery=is_legal_delivery,
        counts_as_ball_faced=counts_as_ball_faced,
        is_boundary_four=dlv.is_boundary_four,
        is_boundary_six=dlv.is_boundary_six,
        extras=tuple(computed_extras),
        wicket=computed_wicket,
        new_total_runs=new_total_runs,
        new_total_wickets=new_total_wickets,
        new_legal_balls_bowled=new_legal_balls,
        over_completed=over_completed,
        innings_completed=innings_completed,
        completion_reason=completion_reason,
        next_striker_id=next_striker_id,
        next_non_striker_id=next_non_striker_id,
        next_bowler_id=next_bowler_id,
    )
