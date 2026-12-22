"""PostgreSQL analytical SQL queries for Points Table/NRR, Leaderboards, H2H, and Charts."""

from fastapi import status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.models.match import Match
from app.models.tournament import Season, Team
from app.schemas.analytics import (
    BattingLeaderRow,
    BowlingLeaderRow,
    HeadToHeadMatchItem,
    HeadToHeadResponse,
    InningsChartSeries,
    MatchChartsResponse,
    OverProgressionPoint,
    StandingsResponse,
    StandingsRow,
    TeamScoreRecord,
    TeamStatisticsResponse,
    TeamWinSummary,
)
from app.services.match_service import format_overs

STANDINGS_SQL = text("""
WITH league_matches AS (
    SELECT
        m.match_id,
        m.team1_id,
        m.team2_id,
        m.winner_team_id,
        m.result_type,
        m.status,
        s.points_for_win,
        s.points_for_tie,
        s.points_for_no_result
    FROM matches m
    JOIN seasons s ON s.season_id = m.season_id
    WHERE m.season_id = :season_id
      AND m.stage = 'league'
      AND m.status IN ('completed', 'no_result', 'abandoned')
),
team_agg AS (
    SELECT
        st.team_id,
        COUNT(lm.match_id) AS played,
        COALESCE(SUM(CASE WHEN lm.winner_team_id = st.team_id THEN 1 ELSE 0 END), 0) AS wins,
        COALESCE(SUM(CASE
            WHEN lm.winner_team_id IS NOT NULL AND lm.winner_team_id <> st.team_id THEN 1
            ELSE 0
        END), 0) AS losses,
        COALESCE(SUM(CASE
            WHEN lm.result_type IN ('no_result', 'abandoned') THEN 1
            ELSE 0
        END), 0) AS no_results,
        COALESCE(SUM(CASE
            WHEN lm.winner_team_id = st.team_id THEN lm.points_for_win
            WHEN lm.result_type = 'tie' THEN lm.points_for_tie
            WHEN lm.result_type IN ('no_result', 'abandoned') THEN lm.points_for_no_result
            ELSE 0
        END), 0) AS points,
        COALESCE(SUM(CASE
            WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_runs_scored
            ELSE 0
        END), 0) AS for_runs,
        COALESCE(SUM(CASE
            WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_balls_faced
            ELSE 0
        END), 0) AS for_balls,
        COALESCE(SUM(CASE
            WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_runs_conceded
            ELSE 0
        END), 0) AS against_runs,
        COALESCE(SUM(CASE
            WHEN lm.result_type NOT IN ('no_result', 'abandoned') THEN tms.nrr_balls_bowled
            ELSE 0
        END), 0) AS against_balls
    FROM season_teams st
    LEFT JOIN league_matches lm
           ON lm.team1_id = st.team_id OR lm.team2_id = st.team_id
    LEFT JOIN team_match_statistics tms
           ON tms.match_id = lm.match_id AND tms.team_id = st.team_id
    WHERE st.season_id = :season_id
    GROUP BY st.team_id
),
nrr_calc AS (
    SELECT
        ta.*,
        (
            CASE WHEN ta.for_balls > 0
                 THEN (ta.for_runs::NUMERIC * 6.0 / ta.for_balls)
                 ELSE 0.0
            END
            -
            CASE WHEN ta.against_balls > 0
                 THEN (ta.against_runs::NUMERIC * 6.0 / ta.against_balls)
                 ELSE 0.0
            END
        ) AS raw_nrr
    FROM team_agg ta
)
SELECT
    ROW_NUMBER() OVER (
        ORDER BY nc.points DESC, nc.wins DESC, nc.raw_nrr DESC, t.name ASC
    ) AS position,
    t.team_id,
    t.name AS team_name,
    t.short_name,
    t.primary_color,
    nc.played,
    nc.wins,
    nc.losses,
    nc.no_results,
    nc.points,
    ROUND(nc.raw_nrr, 3) AS net_run_rate,
    nc.for_runs,
    nc.for_balls,
    nc.against_runs,
    nc.against_balls
FROM nrr_calc nc
JOIN teams t ON t.team_id = nc.team_id
ORDER BY position ASC;
""")

RECENT_FORM_SQL = text("""
WITH team_games AS (
    SELECT
        t.team_id,
        m.scheduled_start_utc,
        m.match_number,
        CASE
            WHEN m.winner_team_id = t.team_id THEN 'W'
            WHEN m.result_type IN ('no_result', 'abandoned') THEN 'NR'
            WHEN m.result_type = 'tie' THEN 'T'
            ELSE 'L'
        END AS outcome,
        ROW_NUMBER() OVER (
            PARTITION BY t.team_id
            ORDER BY m.scheduled_start_utc DESC, m.match_number DESC
        ) AS rn
    FROM season_teams t
    JOIN matches m
      ON m.season_id = t.season_id
     AND (m.team1_id = t.team_id OR m.team2_id = t.team_id)
    WHERE t.season_id = :season_id
      AND m.stage = 'league'
      AND m.status IN ('completed', 'no_result', 'abandoned')
)
SELECT team_id, outcome
FROM team_games
WHERE rn <= 5
ORDER BY team_id, rn DESC;
""")

BATTING_LEADERS_SQL = text("""
WITH filtered AS (
    SELECT
        pms.*,
        t.short_name AS team_short_name,
        m.scheduled_start_utc
    FROM player_match_statistics pms
    JOIN matches m ON m.match_id = pms.match_id
    JOIN teams t ON t.team_id = pms.team_id
    WHERE pms.is_super_over = FALSE
      AND (CAST(:season_id AS INTEGER) IS NULL OR m.season_id = CAST(:season_id AS INTEGER))
),
latest_team AS (
    SELECT DISTINCT ON (player_id)
        player_id,
        team_short_name
    FROM filtered
    ORDER BY player_id, scheduled_start_utc DESC
),
agg AS (
    SELECT
        f.player_id,
        COUNT(*) AS matches,
        SUM(CASE WHEN f.balls_faced > 0 OR f.is_dismissed THEN 1 ELSE 0 END) AS innings,
        SUM(f.runs_scored) AS runs,
        SUM(f.balls_faced) AS balls_faced,
        MAX(f.runs_scored) AS highest_score,
        SUM(f.fours) AS fours,
        SUM(f.sixes) AS sixes,
        SUM(CASE WHEN f.runs_scored >= 50 AND f.runs_scored < 100 THEN 1 ELSE 0 END) AS fifties,
        SUM(CASE WHEN f.runs_scored >= 100 THEN 1 ELSE 0 END) AS hundreds,
        SUM(CASE WHEN f.is_dismissed THEN 1 ELSE 0 END) AS dismissals
    FROM filtered f
    GROUP BY f.player_id
)
SELECT
    p.player_id,
    p.full_name,
    lt.team_short_name,
    a.matches,
    a.innings,
    a.runs,
    a.balls_faced,
    a.highest_score,
    CASE WHEN a.dismissals > 0
         THEN ROUND(a.runs::NUMERIC / a.dismissals, 2)
         ELSE a.runs::NUMERIC
    END AS batting_avg,
    CASE WHEN a.balls_faced > 0
         THEN ROUND((a.runs::NUMERIC * 100.0) / a.balls_faced, 2)
         ELSE 0.00
    END AS strike_rate,
    a.fours,
    a.sixes,
    a.fifties,
    a.hundreds
FROM agg a
JOIN players p ON p.player_id = a.player_id
LEFT JOIN latest_team lt ON lt.player_id = a.player_id
WHERE a.innings >= :min_innings
""")

BOWLING_LEADERS_SQL = text("""
WITH filtered AS (
    SELECT
        pms.*,
        t.short_name AS team_short_name,
        m.scheduled_start_utc
    FROM player_match_statistics pms
    JOIN matches m ON m.match_id = pms.match_id
    JOIN teams t ON t.team_id = pms.team_id
    WHERE pms.is_super_over = FALSE
      AND pms.balls_bowled > 0
      AND (CAST(:season_id AS INTEGER) IS NULL OR m.season_id = CAST(:season_id AS INTEGER))
),
latest_team AS (
    SELECT DISTINCT ON (player_id)
        player_id,
        team_short_name
    FROM filtered
    ORDER BY player_id, scheduled_start_utc DESC
),
best_spell AS (
    SELECT DISTINCT ON (player_id)
        player_id,
        wickets_taken AS best_wkts,
        runs_conceded AS best_runs
    FROM filtered
    ORDER BY player_id, wickets_taken DESC, runs_conceded ASC
),
agg AS (
    SELECT
        f.player_id,
        COUNT(*) AS matches,
        SUM(f.balls_bowled) AS legal_balls,
        SUM(f.maidens) AS maidens,
        SUM(f.runs_conceded) AS runs_conceded,
        SUM(f.wickets_taken) AS wickets
    FROM filtered f
    GROUP BY f.player_id
)
SELECT
    p.player_id,
    p.full_name,
    lt.team_short_name,
    a.matches,
    a.legal_balls,
    a.maidens,
    a.runs_conceded,
    a.wickets,
    bs.best_wkts,
    bs.best_runs,
    CASE WHEN a.wickets > 0
         THEN ROUND(a.runs_conceded::NUMERIC / a.wickets, 2)
         ELSE 999.99
    END AS bowling_avg,
    CASE WHEN a.legal_balls > 0
         THEN ROUND((a.runs_conceded::NUMERIC * 6.0) / a.legal_balls, 2)
         ELSE 0.00
    END AS economy,
    CASE WHEN a.wickets > 0
         THEN ROUND(a.legal_balls::NUMERIC / a.wickets, 2)
         ELSE 999.99
    END AS bowling_sr
FROM agg a
JOIN players p ON p.player_id = a.player_id
LEFT JOIN latest_team lt ON lt.player_id = a.player_id
LEFT JOIN best_spell bs ON bs.player_id = a.player_id
WHERE a.legal_balls >= :min_balls
""")

MATCH_OVER_PROGRESSION_SQL = text("""
WITH over_agg AS (
    SELECT
        i.innings_id,
        i.innings_number,
        i.batting_team_id,
        t.name AS team_name,
        t.short_name AS team_short_name,
        t.primary_color,
        d.over_number,
        SUM(d.total_runs) AS runs_in_over,
        COUNT(w.wicket_id) FILTER (
            WHERE w.is_active = TRUE AND w.counts_as_team_wicket = TRUE
        ) AS wickets_in_over
    FROM innings i
    JOIN teams t ON t.team_id = i.batting_team_id
    JOIN deliveries d ON d.innings_id = i.innings_id AND d.is_active = TRUE
    LEFT JOIN wickets w ON w.delivery_id = d.delivery_id AND w.is_active = TRUE
    WHERE i.match_id = :match_id
      AND i.is_super_over = FALSE
    GROUP BY
        i.innings_id, i.innings_number, i.batting_team_id,
        t.name, t.short_name, t.primary_color, d.over_number
)
SELECT
    innings_id,
    innings_number,
    batting_team_id,
    team_name,
    team_short_name,
    primary_color,
    over_number,
    runs_in_over,
    SUM(runs_in_over) OVER (
        PARTITION BY innings_id ORDER BY over_number ASC
    ) AS cumulative_runs,
    wickets_in_over,
    SUM(wickets_in_over) OVER (
        PARTITION BY innings_id ORDER BY over_number ASC
    ) AS cumulative_wickets
FROM over_agg
ORDER BY innings_number ASC, over_number ASC;
""")

RUN_BREAKDOWN_SQL = text("""
SELECT
    i.innings_id,
    COALESCE(SUM(CASE WHEN d.batter_runs = 0 AND d.extra_runs = 0 THEN 1 ELSE 0 END), 0) AS dots,
    COALESCE(
        SUM(CASE WHEN d.batter_runs IN (1, 2, 3) THEN d.batter_runs ELSE 0 END), 0
    ) AS running_runs,
    COALESCE(SUM(CASE WHEN d.is_boundary_four THEN d.batter_runs ELSE 0 END), 0) AS runs_from_fours,
    COALESCE(SUM(CASE WHEN d.is_boundary_six THEN d.batter_runs ELSE 0 END), 0) AS runs_from_sixes,
    COALESCE(SUM(d.extra_runs), 0) AS extras
FROM innings i
JOIN deliveries d ON d.innings_id = i.innings_id AND d.is_active = TRUE
WHERE i.match_id = :match_id
  AND i.is_super_over = FALSE
GROUP BY i.innings_id;
""")


def get_season_standings(
    db: Session, season_id: int | None = None
) -> StandingsResponse:
    """Compute official league Points Table & ICC Net Run Rate via PostgreSQL SQL."""
    if season_id is None:
        season = db.execute(
            select(Season).order_by(Season.year.desc()).limit(1)
        ).scalar_one_or_none()
    else:
        season = db.execute(
            select(Season).where(Season.season_id == season_id)
        ).scalar_one_or_none()

    if season is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="SEASON_NOT_FOUND",
            message="Requested season was not found.",
        )

    rows = db.execute(STANDINGS_SQL, {"season_id": season.season_id}).all()
    form_rows = db.execute(RECENT_FORM_SQL, {"season_id": season.season_id}).all()

    form_map: dict[int, list[str]] = {}
    for tid, outcome in form_rows:
        form_map.setdefault(int(tid), []).append(outcome)

    standings = [
        StandingsRow(
            position=int(r.position),
            team_id=int(r.team_id),
            team_name=r.team_name,
            short_name=r.short_name,
            primary_color=r.primary_color,
            played=int(r.played),
            wins=int(r.wins),
            losses=int(r.losses),
            no_results=int(r.no_results),
            points=int(r.points),
            net_run_rate=float(r.net_run_rate),
            for_display=f"{int(r.for_runs)}/{format_overs(int(r.for_balls))}",
            against_display=f"{int(r.against_runs)}/{format_overs(int(r.against_balls))}",
            recent_form=form_map.get(int(r.team_id), []),
        )
        for r in rows
    ]

    return StandingsResponse(
        season_id=season.season_id,
        season_name=season.name,
        season_year=season.year,
        standings=standings,
    )


def get_batting_leaderboard(
    db: Session,
    *,
    season_id: int | None = None,
    metric: str = "most_runs",
    min_innings: int = 1,
    limit: int = 15,
) -> list[BattingLeaderRow]:
    rows = db.execute(
        BATTING_LEADERS_SQL,
        {"season_id": season_id, "min_innings": min_innings},
    ).all()

    key_funcs = {
        "most_runs": lambda r: (-int(r.runs), -float(r.strike_rate)),
        "highest_score": lambda r: (-int(r.highest_score), -int(r.runs)),
        "best_average": lambda r: (-float(r.batting_avg), -int(r.runs)),
        "best_strike_rate": lambda r: (-float(r.strike_rate), -int(r.runs)),
        "most_fours": lambda r: (-int(r.fours), -int(r.runs)),
        "most_sixes": lambda r: (-int(r.sixes), -int(r.runs)),
        "most_fifties": lambda r: (-int(r.fifties), -int(r.runs)),
        "most_hundreds": lambda r: (-int(r.hundreds), -int(r.runs)),
    }
    ordered = sorted(rows, key=key_funcs.get(metric, key_funcs["most_runs"]))[:limit]

    return [
        BattingLeaderRow(
            rank=idx,
            player_id=int(r.player_id),
            full_name=r.full_name,
            team_short_name=r.team_short_name,
            matches=int(r.matches),
            innings=int(r.innings),
            runs=int(r.runs),
            balls_faced=int(r.balls_faced),
            highest_score=int(r.highest_score),
            average=float(r.batting_avg),
            strike_rate=float(r.strike_rate),
            fours=int(r.fours),
            sixes=int(r.sixes),
            fifties=int(r.fifties),
            hundreds=int(r.hundreds),
        )
        for idx, r in enumerate(ordered, start=1)
    ]


def get_bowling_leaderboard(
    db: Session,
    *,
    season_id: int | None = None,
    metric: str = "most_wickets",
    min_overs: int = 1,
    limit: int = 15,
) -> list[BowlingLeaderRow]:
    rows = db.execute(
        BOWLING_LEADERS_SQL,
        {"season_id": season_id, "min_balls": min_overs * 6},
    ).all()

    key_funcs = {
        "most_wickets": lambda r: (-int(r.wickets), float(r.economy)),
        "best_figures": lambda r: (-int(r.best_wkts), int(r.best_runs)),
        "best_average": lambda r: (float(r.bowling_avg), -int(r.wickets)),
        "best_economy": lambda r: (float(r.economy), -int(r.legal_balls)),
        "best_strike_rate": lambda r: (float(r.bowling_sr), -int(r.wickets)),
        "most_maidens": lambda r: (-int(r.maidens), float(r.economy)),
    }
    ordered = sorted(rows, key=key_funcs.get(metric, key_funcs["most_wickets"]))[:limit]

    return [
        BowlingLeaderRow(
            rank=idx,
            player_id=int(r.player_id),
            full_name=r.full_name,
            team_short_name=r.team_short_name,
            matches=int(r.matches),
            overs=format_overs(int(r.legal_balls)),
            legal_balls=int(r.legal_balls),
            maidens=int(r.maidens),
            runs_conceded=int(r.runs_conceded),
            wickets=int(r.wickets),
            best_figures=f"{int(r.best_wkts)}/{int(r.best_runs)}",
            average=float(r.bowling_avg) if int(r.wickets) > 0 else 0.0,
            economy=float(r.economy),
            strike_rate=float(r.bowling_sr) if int(r.wickets) > 0 else 0.0,
        )
        for idx, r in enumerate(ordered, start=1)
    ]


def get_team_statistics(
    db: Session, season_id: int | None = None
) -> TeamStatisticsResponse:
    summary_sql = text("""
        SELECT
            t.team_id,
            t.name AS team_name,
            t.short_name,
            t.primary_color,
            COUNT(m.match_id) AS played,
            COALESCE(SUM(CASE WHEN m.winner_team_id = t.team_id THEN 1 ELSE 0 END), 0) AS wins,
            COALESCE(SUM(CASE
                WHEN m.winner_team_id IS NOT NULL AND m.winner_team_id <> t.team_id THEN 1
                ELSE 0
            END), 0) AS losses,
            COALESCE(SUM(CASE
                WHEN m.result_type IN ('no_result', 'abandoned') THEN 1
                ELSE 0
            END), 0) AS no_results,
            COALESCE(MAX(tms.runs_scored), 0) AS highest_score,
            COALESCE(MIN(tms.runs_scored), 0) AS lowest_score
        FROM teams t
        LEFT JOIN matches m
               ON (m.team1_id = t.team_id OR m.team2_id = t.team_id)
              AND m.status IN ('completed', 'no_result', 'abandoned')
              AND (CAST(:season_id AS INTEGER) IS NULL OR m.season_id = CAST(:season_id AS INTEGER))
        LEFT JOIN team_match_statistics tms
               ON tms.match_id = m.match_id AND tms.team_id = t.team_id
        WHERE t.is_active = TRUE
        GROUP BY t.team_id, t.name, t.short_name, t.primary_color
        ORDER BY wins DESC, t.name ASC;
    """)
    s_rows = db.execute(summary_sql, {"season_id": season_id}).all()
    team_summaries = []
    for r in s_rows:
        played = int(r.played)
        wins = int(r.wins)
        win_pct = round((wins * 100.0) / played, 1) if played > 0 else 0.0
        team_summaries.append(
            TeamWinSummary(
                team_id=int(r.team_id),
                team_name=r.team_name,
                short_name=r.short_name,
                primary_color=r.primary_color,
                played=played,
                wins=wins,
                losses=int(r.losses),
                no_results=int(r.no_results),
                win_percentage=win_pct,
                highest_score=int(r.highest_score),
                lowest_score=int(r.lowest_score),
            )
        )

    totals_sql = text("""
        SELECT
            m.match_id,
            s.name AS season_name,
            bat.team_id,
            bat.name AS team_name,
            bat.short_name,
            bowl.short_name AS opponent_short_name,
            i.total_runs AS runs,
            i.total_wickets AS wickets,
            i.legal_balls_bowled
        FROM innings i
        JOIN matches m ON m.match_id = i.match_id
        JOIN seasons s ON s.season_id = m.season_id
        JOIN teams bat ON bat.team_id = i.batting_team_id
        JOIN teams bowl ON bowl.team_id = i.bowling_team_id
        WHERE i.is_super_over = FALSE
          AND i.status = 'completed'
          AND i.legal_balls_bowled >= 30
          AND (CAST(:season_id AS INTEGER) IS NULL OR m.season_id = CAST(:season_id AS INTEGER))
    """)
    t_rows = db.execute(totals_sql, {"season_id": season_id}).all()

    def _to_score_rec(r) -> TeamScoreRecord:
        return TeamScoreRecord(
            match_id=int(r.match_id),
            season_name=r.season_name,
            team_id=int(r.team_id),
            team_name=r.team_name,
            short_name=r.short_name,
            opponent_short_name=r.opponent_short_name,
            runs=int(r.runs),
            wickets=int(r.wickets),
            overs=format_overs(int(r.legal_balls_bowled)),
        )

    highest_totals = [_to_score_rec(r) for r in sorted(t_rows, key=lambda x: -int(x.runs))[:8]]
    lowest_totals = [
        _to_score_rec(r)
        for r in sorted(
            [x for x in t_rows if int(x.wickets) == 10 or int(x.legal_balls_bowled) >= 120],
            key=lambda x: int(x.runs),
        )[:8]
    ]

    return TeamStatisticsResponse(
        season_id=season_id,
        team_summaries=team_summaries,
        highest_totals=highest_totals,
        lowest_totals=lowest_totals,
    )


def get_head_to_head(
    db: Session, team1_id: int, team2_id: int, season_id: int | None = None
) -> HeadToHeadResponse:
    if team1_id == team2_id:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="IDENTICAL_H2H_TEAMS",
            message="Please select two different teams for Head-to-Head comparison.",
        )

    t1 = db.execute(select(Team).where(Team.team_id == team1_id)).scalar_one_or_none()
    t2 = db.execute(select(Team).where(Team.team_id == team2_id)).scalar_one_or_none()
    if t1 is None or t2 is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="TEAM_NOT_FOUND",
            message="One or both teams were not found.",
        )

    h2h_sql = text("""
        SELECT
            m.match_id,
            s.name AS season_name,
            m.match_number,
            m.stage,
            m.winner_team_id,
            m.result_type,
            m.result_summary,
            m.scheduled_start_utc
        FROM matches m
        JOIN seasons s ON s.season_id = m.season_id
        WHERE m.status IN ('completed', 'no_result', 'abandoned')
          AND (
              (m.team1_id = :t1 AND m.team2_id = :t2)
              OR (m.team1_id = :t2 AND m.team2_id = :t1)
          )
          AND (CAST(:season_id AS INTEGER) IS NULL OR m.season_id = CAST(:season_id AS INTEGER))
        ORDER BY m.scheduled_start_utc DESC;
    """)
    rows = db.execute(
        h2h_sql, {"t1": team1_id, "t2": team2_id, "season_id": season_id}
    ).all()

    t1_wins = sum(1 for r in rows if r.winner_team_id == team1_id)
    t2_wins = sum(1 for r in rows if r.winner_team_id == team2_id)
    nr = sum(1 for r in rows if r.result_type in ("no_result", "abandoned"))

    return HeadToHeadResponse(
        team1_id=t1.team_id,
        team1_name=t1.name,
        team1_short_name=t1.short_name,
        team2_id=t2.team_id,
        team2_name=t2.name,
        team2_short_name=t2.short_name,
        total_matches=len(rows),
        team1_wins=t1_wins,
        team2_wins=t2_wins,
        no_results=nr,
        matches=[
            HeadToHeadMatchItem(
                match_id=int(r.match_id),
                season_name=r.season_name,
                match_number=int(r.match_number),
                stage=r.stage,
                winner_team_id=r.winner_team_id,
                result_summary=r.result_summary,
                scheduled_date=r.scheduled_start_utc.date().isoformat(),
            )
            for r in rows
        ],
    )


def get_match_charts(db: Session, match_id: int) -> MatchChartsResponse:
    exists = db.execute(
        select(Match.match_id).where(Match.match_id == match_id)
    ).scalar_one_or_none()
    if exists is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match {match_id} not found.",
        )

    over_rows = db.execute(MATCH_OVER_PROGRESSION_SQL, {"match_id": match_id}).all()
    breakdown_rows = db.execute(RUN_BREAKDOWN_SQL, {"match_id": match_id}).all()
    breakdown_map = {
        int(r.innings_id): {
            "dots": int(r.dots),
            "running_runs": int(r.running_runs),
            "fours_runs": int(r.runs_from_fours),
            "sixes_runs": int(r.runs_from_sixes),
            "extras": int(r.extras),
        }
        for r in breakdown_rows
    }

    grouped: dict[int, InningsChartSeries] = {}
    for r in over_rows:
        iid = int(r.innings_id)
        if iid not in grouped:
            grouped[iid] = InningsChartSeries(
                innings_id=iid,
                innings_number=int(r.innings_number),
                batting_team_id=int(r.batting_team_id),
                batting_team_name=r.team_name,
                batting_team_short_name=r.team_short_name,
                primary_color=r.primary_color,
                overs=[],
                run_breakdown=breakdown_map.get(
                    iid,
                    {"dots": 0, "running_runs": 0, "fours_runs": 0, "sixes_runs": 0, "extras": 0},
                ),
            )
        grouped[iid].overs.append(
            OverProgressionPoint(
                over_number=int(r.over_number),
                runs_in_over=int(r.runs_in_over),
                cumulative_runs=int(r.cumulative_runs),
                wickets_in_over=int(r.wickets_in_over),
                cumulative_wickets=int(r.cumulative_wickets),
            )
        )

    return MatchChartsResponse(
        match_id=match_id,
        innings_series=sorted(grouped.values(), key=lambda x: x.innings_number),
    )
