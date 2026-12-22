"""Deterministic recomputation of derived match statistics from active deliveries.

This module enforces the Single-Source-of-Truth principle: `player_match_statistics`
and `team_match_statistics` are ALWAYS derived strictly from active rows in
`deliveries`, `delivery_extras`, and `wickets` — never manually edited.
"""

from collections import defaultdict
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, joinedload

from app.models.match import Match, MatchPlayer
from app.models.scoring import Delivery, Innings
from app.models.stats import PlayerMatchStatistic, TeamMatchStatistic


def recompute_match_statistics(db: Session, match_id: int) -> None:
    """Recompute player_match_statistics and team_match_statistics for a single match."""
    match = db.execute(select(Match).where(Match.match_id == match_id)).scalar_one()

    innings_list = (
        db.execute(
            select(Innings)
            .where(Innings.match_id == match_id)
            .order_by(Innings.innings_number.asc())
        )
        .scalars()
        .all()
    )

    # Clear existing derived rows for this match inside the current transaction
    db.execute(delete(PlayerMatchStatistic).where(PlayerMatchStatistic.match_id == match_id))
    db.execute(delete(TeamMatchStatistic).where(TeamMatchStatistic.match_id == match_id))

    # Map player_id -> team_id from MatchPlayer (fallback to innings team if absent)
    mp_rows = db.execute(
        select(MatchPlayer.player_id, MatchPlayer.team_id).where(MatchPlayer.match_id == match_id)
    ).all()
    player_team_map: dict[int, int] = {pid: tid for pid, tid in mp_rows}

    # Accumulators keyed by (player_id, is_super_over)
    p_stats: dict[tuple[int, bool], dict[str, int | bool]] = {}

    def get_pstat(player_id: int, team_id: int, is_so: bool) -> dict[str, int | bool]:
        key = (player_id, is_so)
        if key not in p_stats:
            p_stats[key] = {
                "team_id": player_team_map.get(player_id, team_id),
                "runs_scored": 0,
                "balls_faced": 0,
                "fours": 0,
                "sixes": 0,
                "is_dismissed": False,
                "balls_bowled": 0,
                "maidens": 0,
                "runs_conceded": 0,
                "wickets_taken": 0,
                "wides_bowled": 0,
                "noballs_bowled": 0,
                "catches": 0,
                "stumpings": 0,
                "run_outs": 0,
            }
        return p_stats[key]

    # Register every Playing XI player (non-super-over) so matches_played counts accurately
    for pid, tid in mp_rows:
        get_pstat(pid, tid, False)

    # Regular innings team accumulators (Super Overs excluded from NRR & team totals)
    regular_innings: list[Innings] = []
    team_boundaries: dict[int, dict[str, int]] = defaultdict(
        lambda: {"fours": 0, "sixes": 0, "extras_conceded": 0}
    )

    for inn in innings_list:
        is_so = inn.is_super_over
        if not is_so:
            regular_innings.append(inn)

        deliveries = (
            db.execute(
                select(Delivery)
                .options(joinedload(Delivery.extras), joinedload(Delivery.wickets))
                .where(
                    Delivery.innings_id == inn.innings_id,
                    Delivery.is_active.is_(True),
                )
                .order_by(Delivery.innings_sequence.asc())
            )
            .unique()
            .scalars()
            .all()
        )

        # Track bowler over runs & legal balls to identify maiden overs accurately
        over_tracker: dict[tuple[int, int], list[int]] = defaultdict(lambda: [0, 0])

        for dlv in deliveries:
            if dlv.event_type == "delivery":
                bat_stat = get_pstat(dlv.striker_id, inn.batting_team_id, is_so)
                bat_stat["runs_scored"] = int(bat_stat["runs_scored"]) + dlv.batter_runs
                if dlv.counts_as_ball_faced:
                    bat_stat["balls_faced"] = int(bat_stat["balls_faced"]) + 1
                if dlv.is_boundary_four:
                    bat_stat["fours"] = int(bat_stat["fours"]) + 1
                    if not is_so:
                        team_boundaries[inn.batting_team_id]["fours"] += 1
                if dlv.is_boundary_six:
                    bat_stat["sixes"] = int(bat_stat["sixes"]) + 1
                    if not is_so:
                        team_boundaries[inn.batting_team_id]["sixes"] += 1

                bowl_stat = get_pstat(dlv.bowler_id, inn.bowling_team_id, is_so)
                bowl_stat["runs_conceded"] = (
                    int(bowl_stat["runs_conceded"]) + dlv.bowler_conceded_runs
                )
                if dlv.is_legal_delivery:
                    bowl_stat["balls_bowled"] = int(bowl_stat["balls_bowled"]) + 1
                    over_tracker[(dlv.bowler_id, dlv.over_number)][0] += 1
                over_tracker[(dlv.bowler_id, dlv.over_number)][1] += dlv.bowler_conceded_runs

                for ex in dlv.extras:
                    if not is_so:
                        team_boundaries[inn.bowling_team_id]["extras_conceded"] += ex.runs
                    if ex.extra_type == "wide":
                        bowl_stat["wides_bowled"] = int(bowl_stat["wides_bowled"]) + ex.runs
                    elif ex.extra_type == "no_ball":
                        bowl_stat["noballs_bowled"] = int(bowl_stat["noballs_bowled"]) + ex.runs

            for w in dlv.wickets:
                if not w.is_active:
                    continue
                if w.counts_as_team_wicket:
                    d_stat = get_pstat(w.dismissed_player_id, inn.batting_team_id, is_so)
                    d_stat["is_dismissed"] = True
                if w.credited_to_bowler and w.bowler_id is not None:
                    b_stat = get_pstat(w.bowler_id, inn.bowling_team_id, is_so)
                    b_stat["wickets_taken"] = int(b_stat["wickets_taken"]) + 1
                if w.fielder1_player_id is not None:
                    f_stat = get_pstat(w.fielder1_player_id, inn.bowling_team_id, is_so)
                    if w.dismissal_type in ("caught", "caught_and_bowled"):
                        f_stat["catches"] = int(f_stat["catches"]) + 1
                    elif w.dismissal_type == "stumped":
                        f_stat["stumpings"] = int(f_stat["stumpings"]) + 1
                    elif w.dismissal_type == "run_out":
                        f_stat["run_outs"] = int(f_stat["run_outs"]) + 1

        # Award maiden overs (6 legal balls bowled with 0 bowler-conceded runs)
        for (bowler_id, _over_num), (legal_balls, runs_in_over) in over_tracker.items():
            if legal_balls == 6 and runs_in_over == 0:
                b_stat = get_pstat(bowler_id, inn.bowling_team_id, is_so)
                b_stat["maidens"] = int(b_stat["maidens"]) + 1

    now = datetime.now(UTC)
    for (player_id, is_so), data in p_stats.items():
        db.add(
            PlayerMatchStatistic(
                match_id=match_id,
                player_id=player_id,
                team_id=int(data["team_id"]),
                is_super_over=is_so,
                runs_scored=int(data["runs_scored"]),
                balls_faced=int(data["balls_faced"]),
                fours=int(data["fours"]),
                sixes=int(data["sixes"]),
                is_dismissed=bool(data["is_dismissed"]),
                balls_bowled=int(data["balls_bowled"]),
                maidens=int(data["maidens"]),
                runs_conceded=int(data["runs_conceded"]),
                wickets_taken=int(data["wickets_taken"]),
                wides_bowled=int(data["wides_bowled"]),
                noballs_bowled=int(data["noballs_bowled"]),
                catches=int(data["catches"]),
                stumpings=int(data["stumpings"]),
                run_outs=int(data["run_outs"]),
                recomputed_at=now,
            )
        )

    # Compute TeamMatchStatistic with official ICC NRR rules (All-Out + DLS Target Adjustment)
    if len(regular_innings) >= 1:
        inn1 = regular_innings[0]
        inn2 = regular_innings[1] if len(regular_innings) >= 2 else None

        # ICC NRR all-out rule: if all out (10 wickets), count full max_legal_balls quota
        inn1_all_out = inn1.total_wickets >= 10 or inn1.completion_reason == "all_out"
        inn1_nrr_runs = inn1.total_runs
        inn1_nrr_balls = inn1.max_legal_balls if inn1_all_out else inn1.legal_balls_bowled

        inn2_all_out = False
        inn2_nrr_runs = 0
        inn2_nrr_balls = 0
        if inn2 is not None:
            inn2_all_out = inn2.total_wickets >= 10 or inn2.completion_reason == "all_out"
            inn2_nrr_runs = inn2.total_runs
            inn2_nrr_balls = inn2.max_legal_balls if inn2_all_out else inn2.legal_balls_bowled

            # ICC DLS adjustment: if target revised due to rain, Team 1's NRR uses
            # (revised_target - 1) in Team 2's max_legal_balls
            if inn2.is_dls_revised and inn2.target_runs is not None:
                inn1_nrr_runs = inn2.target_runs - 1
                inn1_nrr_balls = inn2.max_legal_balls

        # No-result / abandoned matches have 0 NRR contribution
        exclude_nrr = match.result_type in ("no_result", "abandoned")

        db.add(
            TeamMatchStatistic(
                match_id=match_id,
                team_id=inn1.batting_team_id,
                runs_scored=inn1.total_runs,
                wickets_lost=inn1.total_wickets,
                legal_balls_faced=inn1.legal_balls_bowled,
                is_all_out=inn1_all_out,
                nrr_runs_scored=0 if exclude_nrr else inn1_nrr_runs,
                nrr_balls_faced=0 if exclude_nrr else inn1_nrr_balls,
                nrr_runs_conceded=0 if exclude_nrr else inn2_nrr_runs,
                nrr_balls_bowled=0 if exclude_nrr else inn2_nrr_balls,
                fours=team_boundaries[inn1.batting_team_id]["fours"],
                sixes=team_boundaries[inn1.batting_team_id]["sixes"],
                extras_conceded=team_boundaries[inn1.batting_team_id]["extras_conceded"],
                recomputed_at=now,
            )
        )

        if inn2 is not None:
            db.add(
                TeamMatchStatistic(
                    match_id=match_id,
                    team_id=inn2.batting_team_id,
                    runs_scored=inn2.total_runs,
                    wickets_lost=inn2.total_wickets,
                    legal_balls_faced=inn2.legal_balls_bowled,
                    is_all_out=inn2_all_out,
                    nrr_runs_scored=0 if exclude_nrr else inn2_nrr_runs,
                    nrr_balls_faced=0 if exclude_nrr else inn2_nrr_balls,
                    nrr_runs_conceded=0 if exclude_nrr else inn1_nrr_runs,
                    nrr_balls_bowled=0 if exclude_nrr else inn1_nrr_balls,
                    fours=team_boundaries[inn2.batting_team_id]["fours"],
                    sixes=team_boundaries[inn2.batting_team_id]["sixes"],
                    extras_conceded=team_boundaries[inn2.batting_team_id]["extras_conceded"],
                    recomputed_at=now,
                )
            )
