"""Explicit PostgreSQL CTE queries for Scorecards, Fall of Wickets, and Commentary."""

from fastapi import status
from sqlalchemy import select, text
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import APIError
from app.models.match import Match
from app.models.scoring import Delivery, Innings
from app.models.tournament import Player, Team
from app.schemas.scoring import (
    BattingScorecardRow,
    BowlingScorecardRow,
    CommentaryItem,
    ExtrasBreakdown,
    FallOfWicketRow,
    InningsScorecardOut,
    LiveBatterSummary,
    LiveBowlerSummary,
    LiveMatchStateOut,
    ScorecardResponse,
)
from app.services.match_service import format_overs

BATTING_SCORECARD_SQL = text("""
WITH batter_agg AS (
    SELECT
        d.striker_id AS player_id,
        MIN(d.innings_sequence) AS first_ball_seq,
        SUM(d.batter_runs) AS runs,
        SUM(CASE WHEN d.counts_as_ball_faced THEN 1 ELSE 0 END) AS balls_faced,
        SUM(CASE WHEN d.is_boundary_four THEN 1 ELSE 0 END) AS fours,
        SUM(CASE WHEN d.is_boundary_six THEN 1 ELSE 0 END) AS sixes
    FROM deliveries d
    WHERE d.innings_id = :innings_id
      AND d.is_active = TRUE
      AND d.event_type = 'delivery'
    GROUP BY d.striker_id
),
crease_non_strikers AS (
    SELECT
        d.non_striker_id AS player_id,
        MIN(d.innings_sequence) AS first_ball_seq
    FROM deliveries d
    WHERE d.innings_id = :innings_id
      AND d.is_active = TRUE
      AND d.event_type = 'delivery'
    GROUP BY d.non_striker_id
),
all_batters AS (
    SELECT
        COALESCE(b.player_id, ns.player_id) AS player_id,
        LEAST(
            COALESCE(b.first_ball_seq, 999999),
            COALESCE(ns.first_ball_seq, 999999)
        ) AS arrival_seq,
        COALESCE(b.runs, 0) AS runs,
        COALESCE(b.balls_faced, 0) AS balls_faced,
        COALESCE(b.fours, 0) AS fours,
        COALESCE(b.sixes, 0) AS sixes
    FROM batter_agg b
    FULL OUTER JOIN crease_non_strikers ns ON ns.player_id = b.player_id
)
SELECT
    ab.player_id,
    p.full_name,
    ab.runs,
    ab.balls_faced,
    ab.fours,
    ab.sixes,
    CASE WHEN ab.balls_faced > 0
         THEN ROUND((ab.runs::NUMERIC * 100.0) / ab.balls_faced, 2)
         ELSE 0.00
    END AS strike_rate,
    w.dismissal_type,
    w.counts_as_team_wicket,
    bowler.full_name AS bowler_name,
    f1.full_name AS fielder1_name
FROM all_batters ab
JOIN players p ON p.player_id = ab.player_id
LEFT JOIN wickets w
       ON w.innings_id = :innings_id
      AND w.dismissed_player_id = ab.player_id
      AND w.is_active = TRUE
      AND w.counts_as_team_wicket = TRUE
LEFT JOIN players bowler ON bowler.player_id = w.bowler_id
LEFT JOIN players f1 ON f1.player_id = w.fielder1_player_id
ORDER BY ab.arrival_seq ASC;
""")

BOWLING_SCORECARD_SQL = text("""
WITH over_summary AS (
    SELECT
        d.bowler_id,
        d.over_number,
        MIN(d.innings_sequence) AS first_seq,
        SUM(CASE WHEN d.is_legal_delivery THEN 1 ELSE 0 END) AS legal_balls,
        SUM(d.bowler_conceded_runs) AS runs_in_over
    FROM deliveries d
    WHERE d.innings_id = :innings_id
      AND d.is_active = TRUE
      AND d.event_type = 'delivery'
    GROUP BY d.bowler_id, d.over_number
),
bowler_extras AS (
    SELECT
        d.bowler_id,
        COALESCE(SUM(CASE WHEN de.extra_type = 'wide' THEN de.runs ELSE 0 END), 0) AS wides,
        COALESCE(SUM(CASE WHEN de.extra_type = 'no_ball' THEN de.runs ELSE 0 END), 0) AS no_balls
    FROM deliveries d
    JOIN delivery_extras de ON de.delivery_id = d.delivery_id
    WHERE d.innings_id = :innings_id
      AND d.is_active = TRUE
    GROUP BY d.bowler_id
),
bowler_wickets AS (
    SELECT
        w.bowler_id,
        COUNT(*) AS wickets
    FROM wickets w
    WHERE w.innings_id = :innings_id
      AND w.is_active = TRUE
      AND w.credited_to_bowler = TRUE
    GROUP BY w.bowler_id
)
SELECT
    p.player_id,
    p.full_name,
    SUM(o.legal_balls) AS legal_balls,
    SUM(CASE WHEN o.legal_balls = 6 AND o.runs_in_over = 0 THEN 1 ELSE 0 END) AS maidens,
    SUM(o.runs_in_over) AS runs_conceded,
    COALESCE(bw.wickets, 0) AS wickets,
    COALESCE(be.wides, 0) AS wides,
    COALESCE(be.no_balls, 0) AS no_balls,
    CASE WHEN SUM(o.legal_balls) > 0
         THEN ROUND((SUM(o.runs_in_over)::NUMERIC * 6.0) / SUM(o.legal_balls), 2)
         ELSE 0.00
    END AS economy,
    MIN(o.first_seq) AS first_bowled_seq
FROM over_summary o
JOIN players p ON p.player_id = o.bowler_id
LEFT JOIN bowler_wickets bw ON bw.bowler_id = o.bowler_id
LEFT JOIN bowler_extras be ON be.bowler_id = o.bowler_id
GROUP BY p.player_id, p.full_name, bw.wickets, be.wides, be.no_balls
ORDER BY first_bowled_seq ASC;
""")

EXTRAS_SQL = text("""
SELECT
    de.extra_type,
    COALESCE(SUM(de.runs), 0) AS total_runs
FROM deliveries d
JOIN delivery_extras de ON de.delivery_id = d.delivery_id
WHERE d.innings_id = :innings_id
  AND d.is_active = TRUE
GROUP BY de.extra_type;
""")

FOW_VIEW_SQL = text("""
SELECT
    wicket_number,
    dismissed_player_id,
    dismissed_player_name,
    dismissal_type,
    team_score_at_fall,
    overs_at_fall
FROM v_fall_of_wickets
WHERE innings_id = :innings_id
ORDER BY wicket_number ASC;
""")


def _format_dismissal(
    dismissal_type: str | None,
    bowler_name: str | None,
    fielder1_name: str | None,
) -> tuple[str, bool]:
    if not dismissal_type:
        return ("not out", False)
    if dismissal_type == "bowled":
        return (f"b {bowler_name}" if bowler_name else "bowled", True)
    if dismissal_type == "lbw":
        return (f"lbw b {bowler_name}" if bowler_name else "lbw", True)
    if dismissal_type == "caught":
        if fielder1_name and bowler_name:
            return (f"c {fielder1_name} b {bowler_name}", True)
        return (f"c & b {bowler_name}" if bowler_name else "caught", True)
    if dismissal_type == "caught_and_bowled":
        return (f"c & b {bowler_name}" if bowler_name else "caught & bowled", True)
    if dismissal_type == "stumped":
        if fielder1_name and bowler_name:
            return (f"st {fielder1_name} b {bowler_name}", True)
        return (f"st b {bowler_name}" if bowler_name else "stumped", True)
    if dismissal_type == "run_out":
        return (f"run out ({fielder1_name})" if fielder1_name else "run out", True)
    if dismissal_type == "hit_wicket":
        return (f"hit wicket b {bowler_name}" if bowler_name else "hit wicket", True)
    return (dismissal_type.replace("_", " "), True)


def _delivery_badge(dlv: Delivery) -> str:
    has_wicket = any(w.is_active and w.counts_as_team_wicket for w in dlv.wickets)
    if has_wicket:
        return "W"
    ex_types = {ex.extra_type: ex.runs for ex in dlv.extras}
    if "wide" in ex_types:
        return f"{ex_types['wide']}wd"
    if "no_ball" in ex_types:
        return f"{dlv.total_runs}nb"
    if "bye" in ex_types:
        return f"{ex_types['bye']}b"
    if "leg_bye" in ex_types:
        return f"{ex_types['leg_bye']}lb"
    if "penalty" in ex_types:
        return f"{ex_types['penalty']}pen"
    return str(dlv.batter_runs)


def _auto_commentary(
    dlv: Delivery, striker_name: str, bowler_name: str
) -> str:
    if dlv.commentary:
        return dlv.commentary
    active_wickets = [w for w in dlv.wickets if w.is_active]
    if active_wickets:
        kind = active_wickets[0].dismissal_type.replace("_", " ")
        return f"WICKET! {bowler_name} to {striker_name} — {kind}!"
    if dlv.is_boundary_six:
        return f"SIX! {bowler_name} to {striker_name}, dispatched over the boundary for 6 runs."
    if dlv.is_boundary_four:
        return f"FOUR! {bowler_name} to {striker_name}, struck cleanly to the rope for 4 runs."
    if dlv.extra_runs > 0:
        labels = ", ".join(f"{e.runs} {e.extra_type.replace('_', ' ')}" for e in dlv.extras)
        return f"{bowler_name} to {striker_name}, {labels} ({dlv.total_runs} total)."
    if dlv.batter_runs == 0:
        return f"{bowler_name} to {striker_name}, no run."
    unit = "run" if dlv.batter_runs == 1 else "runs"
    return f"{bowler_name} to {striker_name}, {dlv.batter_runs} {unit}."


def _build_live_state(
    db: Session,
    inn: Innings,
    bat_team: Team,
    bowl_team: Team,
    batting_rows: list[BattingScorecardRow],
    bowling_rows: list[BowlingScorecardRow],
) -> LiveMatchStateOut:
    crr = (
        round((inn.total_runs * 6.0) / inn.legal_balls_bowled, 2)
        if inn.legal_balls_bowled > 0
        else 0.0
    )
    balls_remaining = max(0, inn.max_legal_balls - inn.legal_balls_bowled)
    runs_needed: int | None = None
    rrr: float | None = None
    if inn.target_runs is not None:
        runs_needed = max(0, inn.target_runs - inn.total_runs)
        rrr = round((runs_needed * 6.0) / balls_remaining, 2) if balls_remaining > 0 else None

    bat_map = {b.player_id: b for b in batting_rows}
    bowl_map = {b.player_id: b for b in bowling_rows}

    def resolve_batter(pid: int | None) -> LiveBatterSummary | None:
        if pid is None:
            return None
        if pid in bat_map:
            b = bat_map[pid]
            return LiveBatterSummary(
                player_id=b.player_id,
                full_name=b.full_name,
                runs=b.runs,
                balls=b.balls,
                fours=b.fours,
                sixes=b.sixes,
                strike_rate=b.strike_rate,
            )
        name = db.execute(
            select(Player.full_name).where(Player.player_id == pid)
        ).scalar_one_or_none()
        if name is None:
            return None
        return LiveBatterSummary(
            player_id=pid, full_name=name, runs=0, balls=0, fours=0, sixes=0, strike_rate=0.0
        )

    def resolve_bowler(pid: int | None) -> LiveBowlerSummary | None:
        if pid is None:
            return None
        if pid in bowl_map:
            b = bowl_map[pid]
            return LiveBowlerSummary(
                player_id=b.player_id,
                full_name=b.full_name,
                overs=b.overs,
                maidens=b.maidens,
                runs=b.runs,
                wickets=b.wickets,
                economy=b.economy,
            )
        name = db.execute(
            select(Player.full_name).where(Player.player_id == pid)
        ).scalar_one_or_none()
        if name is None:
            return None
        return LiveBowlerSummary(
            player_id=pid, full_name=name, overs="0.0", maidens=0, runs=0, wickets=0, economy=0.0
        )

    # Recent 6 deliveries & current partnership since last team wicket
    recent_dlvs = (
        db.execute(
            select(Delivery)
            .options(joinedload(Delivery.extras), joinedload(Delivery.wickets))
            .where(Delivery.innings_id == inn.innings_id, Delivery.is_active.is_(True))
            .order_by(Delivery.innings_sequence.desc())
            .limit(12)
        )
        .unique()
        .scalars()
        .all()
    )
    recent_badges = [_delivery_badge(d) for d in reversed(recent_dlvs[:6])]

    # Current partnership from last team wicket sequence
    last_wicket_seq = db.execute(
        text(
            "SELECT COALESCE(MAX(d.innings_sequence), 0) "
            "FROM wickets w JOIN deliveries d ON d.delivery_id = w.delivery_id "
            "WHERE w.innings_id = :iid AND w.is_active = TRUE AND w.counts_as_team_wicket = TRUE"
        ),
        {"iid": inn.innings_id},
    ).scalar_one()

    part_row = db.execute(
        text(
            "SELECT COALESCE(SUM(total_runs), 0) AS runs, "
            "COALESCE(SUM(CASE WHEN is_legal_delivery THEN 1 ELSE 0 END), 0) AS balls "
            "FROM deliveries "
            "WHERE innings_id = :iid AND is_active = TRUE AND innings_sequence > :seq"
        ),
        {"iid": inn.innings_id, "seq": int(last_wicket_seq)},
    ).one()

    return LiveMatchStateOut(
        innings_id=inn.innings_id,
        innings_number=inn.innings_number,
        is_super_over=inn.is_super_over,
        batting_team_id=bat_team.team_id,
        batting_team_name=bat_team.name,
        batting_team_short_name=bat_team.short_name,
        bowling_team_id=bowl_team.team_id,
        bowling_team_name=bowl_team.name,
        score=inn.total_runs,
        wickets=inn.total_wickets,
        overs=format_overs(inn.legal_balls_bowled),
        legal_balls=inn.legal_balls_bowled,
        max_legal_balls=inn.max_legal_balls,
        target=inn.target_runs,
        current_run_rate=crr,
        required_run_rate=rrr,
        runs_needed=runs_needed,
        balls_remaining=balls_remaining,
        striker=resolve_batter(inn.current_striker_id),
        non_striker=resolve_batter(inn.current_non_striker_id),
        current_bowler=resolve_bowler(inn.current_bowler_id),
        partnership_runs=int(part_row.runs or 0),
        partnership_balls=int(part_row.balls or 0),
        recent_deliveries=recent_badges,
        state_version=inn.state_version,
    )


def get_match_scorecard(db: Session, match_id: int) -> ScorecardResponse:
    """Compute complete multi-innings scorecard using PostgreSQL CTEs and v_fall_of_wickets."""
    match = (
        db.execute(
            select(Match)
            .options(
                joinedload(Match.season),
                joinedload(Match.team1),
                joinedload(Match.team2),
                joinedload(Match.innings_list),
            )
            .where(Match.match_id == match_id)
        )
        .unique()
        .scalar_one_or_none()
    )
    if match is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match {match_id} not found.",
        )

    team_map = {match.team1.team_id: match.team1, match.team2.team_id: match.team2}
    innings_out: list[InningsScorecardOut] = []
    live_state: LiveMatchStateOut | None = None

    for inn in sorted(match.innings_list, key=lambda x: x.innings_number):
        bat_team = team_map[inn.batting_team_id]
        bowl_team = team_map[inn.bowling_team_id]

        bat_rows_raw = db.execute(BATTING_SCORECARD_SQL, {"innings_id": inn.innings_id}).all()
        batting_rows = []
        for r in bat_rows_raw:
            dismissal_text, is_out = _format_dismissal(
                r.dismissal_type, r.bowler_name, r.fielder1_name
            )
            batting_rows.append(
                BattingScorecardRow(
                    player_id=int(r.player_id),
                    full_name=r.full_name,
                    runs=int(r.runs),
                    balls=int(r.balls_faced),
                    fours=int(r.fours),
                    sixes=int(r.sixes),
                    strike_rate=float(r.strike_rate),
                    dismissal_text=dismissal_text,
                    is_out=is_out,
                )
            )

        bowl_rows_raw = db.execute(BOWLING_SCORECARD_SQL, {"innings_id": inn.innings_id}).all()
        bowling_rows = [
            BowlingScorecardRow(
                player_id=int(r.player_id),
                full_name=r.full_name,
                overs=format_overs(int(r.legal_balls)),
                legal_balls=int(r.legal_balls),
                maidens=int(r.maidens),
                runs=int(r.runs_conceded),
                wickets=int(r.wickets),
                economy=float(r.economy),
                wides=int(r.wides),
                no_balls=int(r.no_balls),
            )
            for r in bowl_rows_raw
        ]

        ex_raw = db.execute(EXTRAS_SQL, {"innings_id": inn.innings_id}).all()
        ex_dict = {r.extra_type: int(r.total_runs) for r in ex_raw}
        extras = ExtrasBreakdown(
            total=sum(ex_dict.values()),
            wides=ex_dict.get("wide", 0),
            no_balls=ex_dict.get("no_ball", 0),
            byes=ex_dict.get("bye", 0),
            leg_byes=ex_dict.get("leg_bye", 0),
            penalty=ex_dict.get("penalty", 0),
        )

        fow_raw = db.execute(FOW_VIEW_SQL, {"innings_id": inn.innings_id}).all()
        fow_rows = [
            FallOfWicketRow(
                wicket_number=int(r.wicket_number),
                player_id=int(r.dismissed_player_id),
                player_name=r.dismissed_player_name,
                dismissal_type=r.dismissal_type,
                score=int(r.team_score_at_fall),
                overs=r.overs_at_fall,
            )
            for r in fow_raw
        ]

        rr = (
            round((inn.total_runs * 6.0) / inn.legal_balls_bowled, 2)
            if inn.legal_balls_bowled > 0
            else 0.0
        )

        innings_out.append(
            InningsScorecardOut(
                innings_id=inn.innings_id,
                innings_number=inn.innings_number,
                is_super_over=inn.is_super_over,
                batting_team_id=bat_team.team_id,
                batting_team_name=bat_team.name,
                batting_team_short_name=bat_team.short_name,
                bowling_team_id=bowl_team.team_id,
                bowling_team_name=bowl_team.name,
                status=inn.status,
                completion_reason=inn.completion_reason,
                total_runs=inn.total_runs,
                total_wickets=inn.total_wickets,
                legal_balls_bowled=inn.legal_balls_bowled,
                max_legal_balls=inn.max_legal_balls,
                overs=format_overs(inn.legal_balls_bowled),
                run_rate=rr,
                target_runs=inn.target_runs,
                is_dls_revised=inn.is_dls_revised,
                extras=extras,
                batting=batting_rows,
                bowling=bowling_rows,
                fall_of_wickets=fow_rows,
            )
        )

        if inn.status == "in_progress":
            live_state = _build_live_state(
                db, inn, bat_team, bowl_team, batting_rows, bowling_rows
            )

    return ScorecardResponse(
        match_id=match.match_id,
        season_name=match.season.name,
        match_number=match.match_number,
        stage=match.stage,
        status=match.status,
        result_summary=match.result_summary,
        provenance_status=match.provenance_status,
        live_state=live_state,
        innings=innings_out,
    )


def get_match_commentary(
    db: Session,
    match_id: int,
    *,
    innings_number: int | None = None,
    over_number: int | None = None,
    limit: int = 50,
) -> list[CommentaryItem]:
    """Return reverse-chronological ball-by-ball commentary for a match."""
    inn_filters = [Innings.match_id == match_id]
    if innings_number is not None:
        inn_filters.append(Innings.innings_number == innings_number)

    innings_rows = (
        db.execute(
            select(Innings).where(*inn_filters).order_by(Innings.innings_number.desc())
        )
        .scalars()
        .all()
    )
    if not innings_rows:
        return []

    inn_map = {i.innings_id: i.innings_number for i in innings_rows}
    dlv_filters = [
        Delivery.innings_id.in_(list(inn_map.keys())),
        Delivery.is_active.is_(True),
    ]
    if over_number is not None:
        dlv_filters.append(Delivery.over_number == over_number)

    dlvs = (
        db.execute(
            select(Delivery)
            .options(joinedload(Delivery.extras), joinedload(Delivery.wickets))
            .where(*dlv_filters)
            .order_by(Delivery.innings_id.desc(), Delivery.innings_sequence.desc())
            .limit(limit)
        )
        .unique()
        .scalars()
        .all()
    )

    player_ids = {d.striker_id for d in dlvs} | {d.bowler_id for d in dlvs}
    player_names: dict[int, str] = {}
    if player_ids:
        player_names = {
            pid: name
            for pid, name in db.execute(
                select(Player.player_id, Player.full_name).where(Player.player_id.in_(player_ids))
            ).all()
        }

    items: list[CommentaryItem] = []
    for d in dlvs:
        s_name = player_names.get(d.striker_id, f"Player #{d.striker_id}")
        b_name = player_names.get(d.bowler_id, f"Player #{d.bowler_id}")
        ball_disp = (
            f"{d.over_number - 1}.{d.legal_ball_in_over}"
            if d.legal_ball_in_over is not None
            else f"{d.over_number - 1}.{d.ball_in_over}*"
        )
        items.append(
            CommentaryItem(
                delivery_id=d.delivery_id,
                innings_id=d.innings_id,
                innings_number=inn_map[d.innings_id],
                innings_sequence=d.innings_sequence,
                over_number=d.over_number,
                ball_in_over=d.ball_in_over,
                legal_ball_in_over=d.legal_ball_in_over,
                ball_display=ball_disp,
                striker_name=s_name,
                bowler_name=b_name,
                batter_runs=d.batter_runs,
                extra_runs=d.extra_runs,
                total_runs=d.total_runs,
                badge=_delivery_badge(d),
                is_wicket=any(w.is_active and w.counts_as_team_wicket for w in d.wickets),
                is_four=d.is_boundary_four,
                is_six=d.is_boundary_six,
                commentary=_auto_commentary(d, s_name, b_name),
            )
        )
    return items
