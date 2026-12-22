"""Exhaustive TDD unit tests for MCC T20 Cricket Scoring Rules (Section 16-C)."""

import pytest

from app.scoring.rules import (
    DeliveryInput,
    ExtraInput,
    InningsSnapshot,
    ScoringRuleError,
    WicketInput,
    evaluate_delivery,
)

S1 = 101  # Striker
S2 = 102  # Non-striker
S3 = 103  # Next batter
B1 = 201  # Bowler 1
B2 = 202  # Bowler 2
F1 = 205  # Fielder 1


def test_dot_ball_and_normal_scoring_runs() -> None:
    # Dot ball: striker retains strike
    res0 = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=0),
    )
    assert res0.total_runs == 0
    assert res0.is_legal_delivery is True
    assert res0.counts_as_ball_faced is True
    assert res0.next_striker_id == S1
    assert res0.next_non_striker_id == S2

    # Single: strike rotates
    res1 = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=1),
    )
    assert res1.total_runs == 1
    assert res1.bowler_conceded_runs == 1
    assert res1.next_striker_id == S2
    assert res1.next_non_striker_id == S1

    # Two runs: striker retains strike
    res2 = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=2),
    )
    assert res2.next_striker_id == S1

    # Three runs: strike rotates
    res3 = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=3),
    )
    assert res3.next_striker_id == S2

    # Four & Six boundaries
    res4 = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=4, is_boundary_four=True
        ),
    )
    assert res4.is_boundary_four is True and res4.next_striker_id == S1

    res6 = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=6, is_boundary_six=True
        ),
    )
    assert res6.is_boundary_six is True and res6.bowler_conceded_runs == 6


def test_wide_delivery_rules_and_running_wides() -> None:
    # Standard 1 wide: illegal, NOT ball faced, charged to bowler, no strike swap
    res = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            extras=(ExtraInput("wide", 1),),
        ),
    )
    assert res.is_legal_delivery is False
    assert res.legal_ball_in_over is None
    assert res.counts_as_ball_faced is False
    assert res.total_runs == 1
    assert res.bowler_conceded_runs == 1
    assert res.next_striker_id == S1

    # 2 wides (1 wide penalty + 1 run completed): strike rotates!
    res_2w = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            extras=(ExtraInput("wide", 2),),
        ),
    )
    assert res_2w.bowler_conceded_runs == 2
    assert res_2w.next_striker_id == S2

    # 5 wides (1 wide + 4 boundary): striker stays on strike
    res_5w = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            extras=(ExtraInput("wide", 5),),
        ),
    )
    assert res_5w.total_runs == 5
    assert res_5w.bowler_conceded_runs == 5
    assert res_5w.next_striker_id == S1


def test_no_ball_counts_as_ball_faced_and_composite_extras() -> None:
    # No-Ball + 4 off bat: 5 runs, bowler charged 5, illegal ball, DOES count as ball faced
    res_nb_bat = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            batter_runs=4,
            is_boundary_four=True,
            extras=(ExtraInput("no_ball", 1),),
        ),
    )
    assert res_nb_bat.is_legal_delivery is False
    assert res_nb_bat.counts_as_ball_faced is True
    assert res_nb_bat.total_runs == 5
    assert res_nb_bat.bowler_conceded_runs == 5

    # Composite Extra: No-Ball (1) + 4 Byes = 5 total, bowler charged ONLY 1!
    res_nb_byes = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            batter_runs=0,
            extras=(ExtraInput("no_ball", 1), ExtraInput("bye", 4)),
        ),
    )
    assert res_nb_byes.total_runs == 5
    assert res_nb_byes.extra_runs == 5
    assert res_nb_byes.bowler_conceded_runs == 1
    assert res_nb_byes.is_legal_delivery is False
    assert res_nb_byes.counts_as_ball_faced is True


def test_byes_leg_byes_and_penalty_runs() -> None:
    # 1 Bye: legal, ball faced, NOT charged to bowler, strike swaps
    res_b = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1, non_striker_id=S2, bowler_id=B1, extras=(ExtraInput("bye", 1),)
        ),
    )
    assert res_b.is_legal_delivery is True
    assert res_b.counts_as_ball_faced is True
    assert res_b.bowler_conceded_runs == 0
    assert res_b.total_runs == 1
    assert res_b.next_striker_id == S2

    # 2 Leg-Byes: legal, NOT charged to bowler, striker stays
    res_lb = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1, non_striker_id=S2, bowler_id=B1, extras=(ExtraInput("leg_bye", 2),)
        ),
    )
    assert res_lb.bowler_conceded_runs == 0
    assert res_lb.next_striker_id == S1

    # Standalone 5 Penalty Runs (e.g. ball hits helmet behind keeper)
    res_pen = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            event_type="penalty",
            extras=(ExtraInput("penalty", 5),),
        ),
    )
    assert res_pen.is_legal_delivery is False
    assert res_pen.counts_as_ball_faced is False
    assert res_pen.bowler_conceded_runs == 0
    assert res_pen.total_runs == 5


def test_bowler_credited_and_non_bowler_dismissals() -> None:
    for kind in ("bowled", "caught", "caught_and_bowled", "lbw", "stumped", "hit_wicket"):
        res = evaluate_delivery(
            InningsSnapshot(total_runs=20, legal_balls_bowled=12),
            DeliveryInput(
                striker_id=S1,
                non_striker_id=S2,
                bowler_id=B1,
                wicket=WicketInput(
                    dismissed_player_id=S1, dismissal_type=kind, fielder1_player_id=F1
                ),
                next_batter_id=S3,
            ),
        )
        assert res.wicket is not None
        assert res.wicket.credited_to_bowler is True
        assert res.wicket.counts_as_team_wicket is True
        assert res.wicket.bowler_id == B1
        assert res.new_total_wickets == 1
        assert res.next_striker_id == S3

    # Run-out of non-striker: NOT credited to bowler, counts as team wicket
    res_ro = evaluate_delivery(
        InningsSnapshot(total_runs=35, legal_balls_bowled=24),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            batter_runs=0,
            wicket=WicketInput(
                dismissed_player_id=S2, dismissal_type="run_out", fielder1_player_id=F1
            ),
            next_batter_id=S3,
        ),
    )
    assert res_ro.wicket is not None
    assert res_ro.wicket.credited_to_bowler is False
    assert res_ro.wicket.counts_as_team_wicket is True
    assert res_ro.wicket.bowler_id is None
    assert res_ro.next_striker_id == S1
    assert res_ro.next_non_striker_id == S3

    # Retired hurt: neither bowler wicket nor team wicket
    res_rh = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            wicket=WicketInput(dismissed_player_id=S1, dismissal_type="retired_hurt"),
            next_batter_id=S3,
        ),
    )
    assert res_rh.wicket is not None
    assert res_rh.wicket.counts_as_team_wicket is False
    assert res_rh.wicket.credited_to_bowler is False
    assert res_rh.new_total_wickets == 0


def test_stumped_on_wide_credited_to_bowler_and_invalid_dismissals_rejected() -> None:
    # Stumped off a Wide IS allowed and IS credited to bowler!
    res = evaluate_delivery(
        InningsSnapshot(),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            extras=(ExtraInput("wide", 1),),
            wicket=WicketInput(
                dismissed_player_id=S1, dismissal_type="stumped", fielder1_player_id=F1
            ),
            next_batter_id=S3,
        ),
    )
    assert res.wicket is not None
    assert res.wicket.credited_to_bowler is True
    assert res.is_legal_delivery is False

    # Bowled off a No-Ball must be REJECTED
    with pytest.raises(ScoringRuleError) as exc_info:
        evaluate_delivery(
            InningsSnapshot(),
            DeliveryInput(
                striker_id=S1,
                non_striker_id=S2,
                bowler_id=B1,
                extras=(ExtraInput("no_ball", 1),),
                wicket=WicketInput(dismissed_player_id=S1, dismissal_type="bowled"),
            ),
        )
    assert exc_info.value.code == "DISMISSAL_NOT_ALLOWED_ON_NO_BALL"

    # Wide + Batter Runs must be REJECTED
    with pytest.raises(ScoringRuleError) as exc_wide:
        evaluate_delivery(
            InningsSnapshot(),
            DeliveryInput(
                striker_id=S1,
                non_striker_id=S2,
                bowler_id=B1,
                batter_runs=1,
                extras=(ExtraInput("wide", 1),),
            ),
        )
    assert exc_wide.value.code == "WIDE_WITH_BATTER_RUNS"


def test_over_completion_strike_swap_and_consecutive_bowler_rejection() -> None:
    # 6th legal ball (with 2 prior wides => ball_in_over=8, legal_ball_in_over=6)
    state_ball_6 = InningsSnapshot(
        total_runs=12,
        legal_balls_bowled=5,
        current_over_number=1,
        current_over_ball_count=7,
        current_over_legal_balls=5,
        current_over_bowler_id=B1,
    )
    # Dot ball on 6th legal ball -> over completes & strike swaps (S2 faces next over)
    res_dot = evaluate_delivery(
        state_ball_6, DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=0)
    )
    assert res_dot.over_completed is True
    assert res_dot.legal_ball_in_over == 6
    assert res_dot.ball_in_over == 8
    assert res_dot.next_striker_id == S2
    assert res_dot.next_bowler_id is None

    # Single on 6th legal ball -> odd run swap + over-end swap cancel out -> S1 keeps strike!
    res_single = evaluate_delivery(
        state_ball_6, DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=1)
    )
    assert res_single.over_completed is True
    assert res_single.next_striker_id == S1

    # Same bowler attempting consecutive over -> REJECTED
    state_over_2 = InningsSnapshot(
        total_runs=13,
        legal_balls_bowled=6,
        current_over_number=2,
        current_over_ball_count=0,
        current_over_legal_balls=0,
        previous_over_bowler_id=B1,
    )
    with pytest.raises(ScoringRuleError) as exc_bowler:
        evaluate_delivery(
            state_over_2,
            DeliveryInput(striker_id=S1, non_striker_id=S2, bowler_id=B1, batter_runs=0),
        )
    assert exc_bowler.value.code == "CONSECUTIVE_OVER_BOWLER"


def test_innings_completion_all_out_overs_target_and_super_over() -> None:
    # 1. All-out (10th wicket in regular T20)
    res_all_out = evaluate_delivery(
        InningsSnapshot(total_runs=145, total_wickets=9, legal_balls_bowled=100),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            wicket=WicketInput(dismissed_player_id=S1, dismissal_type="bowled"),
        ),
    )
    assert res_all_out.innings_completed is True
    assert res_all_out.completion_reason == "all_out"

    # 2. Target chased in 2nd innings
    res_chase = evaluate_delivery(
        InningsSnapshot(total_runs=164, target_runs=168, legal_balls_bowled=114),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B2,
            batter_runs=4,
            is_boundary_four=True,
        ),
    )
    assert res_chase.innings_completed is True
    assert res_chase.completion_reason == "target_chased"

    # 3. Super Over all-out at 2nd wicket (MCC T20 Super Over Law!)
    res_so_out = evaluate_delivery(
        InningsSnapshot(
            total_runs=8,
            total_wickets=1,
            legal_balls_bowled=3,
            max_legal_balls=6,
            is_super_over=True,
        ),
        DeliveryInput(
            striker_id=S1,
            non_striker_id=S2,
            bowler_id=B1,
            wicket=WicketInput(
                dismissed_player_id=S1, dismissal_type="caught", fielder1_player_id=F1
            ),
        ),
    )
    assert res_so_out.innings_completed is True
    assert res_so_out.completion_reason == "all_out"
    assert res_so_out.new_total_wickets == 2
