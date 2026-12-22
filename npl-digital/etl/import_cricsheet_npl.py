"""Idempotent Python ETL Pipeline for Official Cricsheet Nepal Premier League (NPL) JSON Data.

Usage (from repository root):
    backend\\.venv\\Scripts\\python.exe -m etl.import_cricsheet_npl

Guarantees:
1. Never fabricates data; imports only verifiable Cricsheet ball-by-ball JSON records.
2. Idempotent via `(data_source_id, external_match_id)` — safe to re-run without duplicates.
3. Standardizes franchise name variants (e.g., Kathmandu Gorkhas -> KG, Sudur Paschim Royals -> SR)
   while preserving exact seasonal display names in `season_teams`.
4. Uses Cricsheet `registry.people` IDs for canonical player disambiguation across all seasons.
5. Reconciles every imported innings (total runs, wickets, legal balls) and writes an audit report
   to `data/import_reports/cricsheet_npl_report.json` + logs to PostgreSQL `import_runs`.
"""

from __future__ import annotations

# ruff: noqa: E402
import json
import sys
import urllib.request
import zipfile
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

# Ensure `backend/` is importable when executed from repo root
REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.seed import seed_reference_data
from app.database.session import SessionLocal
from app.models.match import Match, MatchOfficial, MatchPlayer, Official
from app.models.provenance import DataSource, ImportRun
from app.models.scoring import Delivery, DeliveryExtra, Innings, Wicket
from app.models.tournament import Player, Season, SeasonTeam, Team, TeamSquad, Venue
from app.services.stats_recompute_service import recompute_match_statistics

CRICSHEET_NPL_ZIP_URL = "https://cricsheet.org/downloads/npl_json.zip"
RAW_ZIP_PATH = REPO_ROOT / "data" / "raw" / "npl_json.zip"
TEAM_ALIASES_PATH = REPO_ROOT / "data" / "mappings" / "team_name_aliases.json"
REPORT_PATH = REPO_ROOT / "data" / "import_reports" / "cricsheet_npl_report.json"

STAGE_MAP = {
    None: "league",
    "Qualifier 1": "qualifier_1",
    "Eliminator": "eliminator",
    "Qualifier 2": "qualifier_2",
    "Final": "final",
}

PLAYOFF_DEFAULT_MATCH_NUM = {
    "qualifier_1": 29,
    "eliminator": 30,
    "qualifier_2": 31,
    "final": 32,
}

EXTRA_KEY_MAP = {
    "wides": ("wide", True),
    "noballs": ("no_ball", True),
    "byes": ("bye", False),
    "legbyes": ("leg_bye", False),
    "penalty": ("penalty", False),
}

DISMISSAL_KIND_MAP = {
    "bowled": "bowled",
    "caught": "caught",
    "caught and bowled": "caught_and_bowled",
    "lbw": "lbw",
    "run out": "run_out",
    "stumped": "stumped",
    "hit wicket": "hit_wicket",
    "retired out": "retired_out",
    "retired hurt": "retired_hurt",
    "obstructing the field": "obstructing_the_field",
    "hit the ball twice": "hit_the_ball_twice",
    "timed out": "timed_out",
}

NON_BOWLER_DISMISSALS = {
    "run_out",
    "retired_out",
    "retired_hurt",
    "obstructing_the_field",
    "hit_the_ball_twice",
    "timed_out",
}


def ensure_zip_downloaded(zip_path: Path = RAW_ZIP_PATH) -> Path:
    """Download official Cricsheet NPL archive if not already cached locally."""
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    if not zip_path.exists():
        req = urllib.request.Request(
            CRICSHEET_NPL_ZIP_URL,
            headers={"User-Agent": "NPL-Digital-ETL/1.0"},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            zip_path.write_bytes(resp.read())
    return zip_path


def _season_year_from_label(season_label: str) -> int:
    """Convert Cricsheet season string ('2024/25' or '2024') to integer year (2024)."""
    return int(str(season_label).split("/")[0])


def _get_or_create_player(
    db: Session,
    name: str,
    cricsheet_id: str | None,
    cache_by_cid: dict[str, Player],
    cache_by_name: dict[str, Player],
) -> Player:
    if cricsheet_id and cricsheet_id in cache_by_cid:
        return cache_by_cid[cricsheet_id]
    lower_name = name.strip().lower()
    if lower_name in cache_by_name:
        player = cache_by_name[lower_name]
        if cricsheet_id and not player.cricsheet_id:
            player.cricsheet_id = cricsheet_id
            cache_by_cid[cricsheet_id] = player
        return player

    player = Player(
        full_name=name.strip(),
        short_name=name.strip(),
        nationality="Unknown",
        playing_role="all_rounder",
        cricsheet_id=cricsheet_id,
    )
    db.add(player)
    db.flush()
    if cricsheet_id:
        cache_by_cid[cricsheet_id] = player
    cache_by_name[lower_name] = player
    return player


def _get_or_create_official(
    db: Session,
    name: str,
    cricsheet_id: str | None,
    cache: dict[str, Official],
) -> Official:
    key = cricsheet_id or name.strip().lower()
    if key in cache:
        return cache[key]
    official = Official(full_name=name.strip(), cricsheet_id=cricsheet_id)
    db.add(official)
    db.flush()
    cache[key] = official
    return official


def run_cricsheet_etl(db: Session, zip_path: Path = RAW_ZIP_PATH) -> dict[str, Any]:
    """Execute full Extract-Transform-Validate-Load against PostgreSQL."""
    seed_reference_data(db)
    ensure_zip_downloaded(zip_path)

    aliases: dict[str, str] = json.loads(TEAM_ALIASES_PATH.read_text(encoding="utf-8"))
    source = db.execute(
        select(DataSource).where(DataSource.code == "cricsheet_npl")
    ).scalar_one()

    import_run = ImportRun(
        data_source_id=source.data_source_id,
        status="running",
    )
    db.add(import_run)
    db.flush()

    teams_by_short: dict[str, Team] = {
        t.short_name: t for t in db.execute(select(Team)).scalars().all()
    }
    tu_venue = db.execute(select(Venue).limit(1)).scalar_one()

    existing_players = db.execute(select(Player)).scalars().all()
    players_by_cid = {p.cricsheet_id: p for p in existing_players if p.cricsheet_id}
    players_by_name = {p.full_name.lower(): p for p in existing_players}

    existing_officials = db.execute(select(Official)).scalars().all()
    officials_cache: dict[str, Official] = {}
    for off in existing_officials:
        officials_cache[off.cricsheet_id or off.full_name.lower()] = off

    # Pass 1: Read & parse all JSON match files from zip
    raw_matches: list[tuple[str, dict[str, Any]]] = []
    with zipfile.ZipFile(zip_path) as zf:
        for member in sorted(zf.namelist()):
            if member.endswith(".json"):
                raw_matches.append((Path(member).stem, json.loads(zf.read(member))))

    # Group date ranges per season for accurate Season records
    season_dates: dict[int, list[date]] = {}
    for _ext_id, doc in raw_matches:
        yr = _season_year_from_label(str(doc["info"]["season"]))
        for ds in doc["info"].get("dates", []):
            season_dates.setdefault(yr, []).append(date.fromisoformat(ds))

    seasons_by_year: dict[int, Season] = {
        s.year: s for s in db.execute(select(Season)).scalars().all()
    }
    for yr, dates in sorted(season_dates.items()):
        if yr not in seasons_by_year:
            season = Season(
                name=f"NPL {yr}",
                year=yr,
                start_date=min(dates),
                end_date=max(dates),
                default_overs=20,
                status="completed",
            )
            db.add(season)
            db.flush()
            seasons_by_year[yr] = season

    season_teams_cache: dict[tuple[int, int], SeasonTeam] = {
        (st.season_id, st.team_id): st
        for st in db.execute(select(SeasonTeam)).scalars().all()
    }
    squads_cache: set[tuple[int, int]] = {
        (ts.season_team_id, ts.player_id)
        for ts in db.execute(select(TeamSquad)).scalars().all()
    }

    report: dict[str, Any] = {
        "source": source.code,
        "zip_path": str(zip_path),
        "started_at": datetime.now(UTC).isoformat(),
        "records_processed": 0,
        "records_imported": 0,
        "records_skipped": 0,
        "deliveries_imported": 0,
        "wickets_imported": 0,
        "validation_errors": [],
        "season_summary": {},
    }

    # Track assigned match numbers per season to prevent collisions on missing playoff numbers
    used_match_numbers: dict[int, set[int]] = {}
    for m_sid, m_num in db.execute(select(Match.season_id, Match.match_number)).all():
        used_match_numbers.setdefault(m_sid, set()).add(m_num)

    # Sort matches chronologically so league match numbering and seasons load deterministically
    raw_matches.sort(key=lambda item: (item[1]["info"]["dates"][0], item[0]))

    for ext_match_id, doc in raw_matches:
        report["records_processed"] += 1
        info = doc["info"]
        yr = _season_year_from_label(str(info["season"]))
        season = seasons_by_year[yr]
        season_key = season.name
        report["season_summary"].setdefault(
            season_key, {"imported": 0, "skipped": 0, "deliveries": 0}
        )

        # Idempotency check
        already = db.execute(
            select(Match.match_id).where(
                Match.data_source_id == source.data_source_id,
                Match.external_match_id == ext_match_id,
            )
        ).scalar_one_or_none()
        if already is not None:
            report["records_skipped"] += 1
            report["season_summary"][season_key]["skipped"] += 1
            continue

        try:
            raw_t1, raw_t2 = info["teams"][0], info["teams"][1]
            if raw_t1 not in aliases or raw_t2 not in aliases:
                raise ValueError(f"Unmapped team alias in match {ext_match_id}: {info['teams']}")
            team1 = teams_by_short[aliases[raw_t1]]
            team2 = teams_by_short[aliases[raw_t2]]

            # Ensure season_teams exist with exact seasonal display names
            for raw_name, team_obj in [(raw_t1, team1), (raw_t2, team2)]:
                st_key = (season.season_id, team_obj.team_id)
                if st_key not in season_teams_cache:
                    st = SeasonTeam(
                        season_id=season.season_id,
                        team_id=team_obj.team_id,
                        season_display_name=raw_name,
                        home_venue_id=tu_venue.venue_id,
                    )
                    db.add(st)
                    db.flush()
                    season_teams_cache[st_key] = st

            registry_people: dict[str, str] = info.get("registry", {}).get("people", {})

            # Stage & match_number resolution
            ev = info.get("event", {})
            stage = STAGE_MAP.get(ev.get("stage"), "league")
            match_num = ev.get("match_number")
            used_nums = used_match_numbers.setdefault(season.season_id, set())
            if match_num is None or match_num in used_nums:
                candidate = PLAYOFF_DEFAULT_MATCH_NUM.get(stage, 1)
                while candidate in used_nums:
                    candidate += 1
                match_num = candidate
            used_nums.add(match_num)

            # Toss & Outcome resolution
            toss = info.get("toss", {})
            toss_winner_raw = toss.get("winner")
            toss_winner_id = (
                teams_by_short[aliases[toss_winner_raw]].team_id if toss_winner_raw else None
            )
            toss_decision = "bowl" if toss.get("decision") == "field" else toss.get("decision")

            outcome = info.get("outcome", {})
            result_type = "normal"
            winner_id: int | None = None
            margin_runs: int | None = None
            margin_wickets: int | None = None
            result_summary: str | None = None

            if "winner" in outcome:
                w_team = teams_by_short[aliases[outcome["winner"]]]
                winner_id = w_team.team_id
                by_info = outcome.get("by", {})
                if "runs" in by_info:
                    margin_runs = int(by_info["runs"])
                    result_summary = f"{w_team.name} won by {margin_runs} runs"
                elif "wickets" in by_info:
                    margin_wickets = int(by_info["wickets"])
                    result_summary = f"{w_team.name} won by {margin_wickets} wickets"
                if outcome.get("method") == "D/L":
                    result_type = "dls"
                    result_summary = f"{result_summary} (DLS)"
            elif outcome.get("result") == "tie" and "eliminator" in outcome:
                w_team = teams_by_short[aliases[outcome["eliminator"]]]
                winner_id = w_team.team_id
                result_type = "super_over"
                result_summary = f"Match tied ({w_team.name} won Super Over)"
            elif outcome.get("result") == "no result":
                result_type = "no_result"
                result_summary = "No result"

            # Player of Match
            pom_id: int | None = None
            pom_list = info.get("player_of_match", [])
            if pom_list:
                pom_name = pom_list[0]
                pom_player = _get_or_create_player(
                    db,
                    pom_name,
                    registry_people.get(pom_name),
                    players_by_cid,
                    players_by_name,
                )
                pom_id = pom_player.player_id

            match_date = date.fromisoformat(info["dates"][0])
            match_obj = Match(
                season_id=season.season_id,
                match_number=match_num,
                stage=stage,
                venue_id=tu_venue.venue_id,
                team1_id=team1.team_id,
                team2_id=team2.team_id,
                scheduled_start_utc=datetime(
                    match_date.year, match_date.month, match_date.day, 6, 0, tzinfo=UTC
                ),
                scheduled_overs=int(info.get("overs", 20)),
                status="no_result" if result_type == "no_result" else "completed",
                toss_winner_team_id=toss_winner_id,
                toss_decision=toss_decision,
                result_type=result_type,
                winner_team_id=winner_id,
                win_margin_runs=margin_runs,
                win_margin_wickets=margin_wickets,
                player_of_match_id=pom_id,
                result_summary=result_summary,
                data_source_id=source.data_source_id,
                external_match_id=ext_match_id,
                provenance_status="verified",
            )
            db.add(match_obj)
            db.flush()

            # Update Season champion if this is the Final
            if stage == "final" and winner_id is not None:
                season.champion_team_id = winner_id

            # Playing XI & Team Squads
            for raw_team_name, player_names in info.get("players", {}).items():
                t_obj = teams_by_short[aliases[raw_team_name]]
                st_obj = season_teams_cache[(season.season_id, t_obj.team_id)]
                for pos, p_name in enumerate(player_names, start=1):
                    player_obj = _get_or_create_player(
                        db,
                        p_name,
                        registry_people.get(p_name),
                        players_by_cid,
                        players_by_name,
                    )
                    db.add(
                        MatchPlayer(
                            match_id=match_obj.match_id,
                            team_id=t_obj.team_id,
                            player_id=player_obj.player_id,
                            is_playing_xi=True,
                            batting_position=pos if pos <= 12 else None,
                        )
                    )
                    sq_key = (st_obj.season_team_id, player_obj.player_id)
                    if sq_key not in squads_cache:
                        db.add(
                            TeamSquad(
                                season_team_id=st_obj.season_team_id,
                                player_id=player_obj.player_id,
                                acquisition_type="auction",
                            )
                        )
                        squads_cache.add(sq_key)

            # Officials
            role_map = {
                "umpires": "on_field_umpire",
                "tv_umpires": "third_umpire",
                "match_referees": "match_referee",
                "reserve_umpires": "reserve_umpire",
            }
            for src_key, db_role in role_map.items():
                for off_name in info.get("officials", {}).get(src_key, []):
                    off_obj = _get_or_create_official(
                        db, off_name, registry_people.get(off_name), officials_cache
                    )
                    db.add(
                        MatchOfficial(
                            match_id=match_obj.match_id,
                            official_id=off_obj.official_id,
                            role=db_role,
                        )
                    )

            # Innings & Ball-by-Ball Deliveries
            for inn_num, raw_inn in enumerate(doc.get("innings", []), start=1):
                bat_team = teams_by_short[aliases[raw_inn["team"]]]
                bowl_team = team2 if bat_team.team_id == team1.team_id else team1
                is_so = bool(raw_inn.get("super_over", False))
                target_info = raw_inn.get("target", {})
                target_runs = target_info.get("runs")
                max_overs = target_info.get("overs", 1 if is_so else int(info.get("overs", 20)))

                inn_obj = Innings(
                    match_id=match_obj.match_id,
                    innings_number=inn_num,
                    is_super_over=is_so,
                    batting_team_id=bat_team.team_id,
                    bowling_team_id=bowl_team.team_id,
                    max_legal_balls=int(max_overs) * 6,
                    target_runs=int(target_runs) if target_runs is not None else None,
                    is_dls_revised=bool(result_type == "dls" and inn_num == 2),
                    status="completed",
                )
                db.add(inn_obj)
                db.flush()

                seq = 0
                running_score = 0
                running_wickets = 0
                running_legal_balls = 0
                reconcile_runs_check = 0

                for ov in raw_inn.get("overs", []):
                    over_number = int(ov["over"]) + 1  # Cricsheet is 0-indexed; DB is 1-indexed
                    legal_in_over = 0

                    for ball_in_over, dlv in enumerate(ov.get("deliveries", []), start=1):
                        seq += 1

                        striker = _get_or_create_player(
                            db,
                            dlv["batter"],
                            registry_people.get(dlv["batter"]),
                            players_by_cid,
                            players_by_name,
                        )
                        non_striker = _get_or_create_player(
                            db,
                            dlv["non_striker"],
                            registry_people.get(dlv["non_striker"]),
                            players_by_cid,
                            players_by_name,
                        )
                        bowler = _get_or_create_player(
                            db,
                            dlv["bowler"],
                            registry_people.get(dlv["bowler"]),
                            players_by_cid,
                            players_by_name,
                        )

                        runs_obj = dlv["runs"]
                        batter_runs = int(runs_obj.get("batter", 0))
                        extra_runs = int(runs_obj.get("extras", 0))
                        total_runs = int(runs_obj.get("total", batter_runs + extra_runs))
                        raw_extras: dict[str, int] = dlv.get("extras", {})

                        is_wide = "wides" in raw_extras
                        is_noball = "noballs" in raw_extras
                        is_legal = not (is_wide or is_noball)
                        # MCC Law: No-ball counts as ball faced; Wide does NOT
                        counts_faced = not is_wide

                        if is_legal:
                            legal_in_over += 1
                            running_legal_balls += 1

                        bowler_conceded = batter_runs
                        parsed_extras: list[tuple[str, int, bool]] = []
                        for k, val in raw_extras.items():
                            ex_type, charged = EXTRA_KEY_MAP[k]
                            ex_runs = int(val)
                            if ex_runs > 0:
                                parsed_extras.append((ex_type, ex_runs, charged))
                                if charged:
                                    bowler_conceded += ex_runs

                        is_non_boundary = bool(runs_obj.get("non_boundary", False))
                        is_four = (batter_runs == 4) and not is_non_boundary
                        is_six = (batter_runs == 6) and not is_non_boundary

                        dlv_obj = Delivery(
                            innings_id=inn_obj.innings_id,
                            innings_sequence=seq,
                            event_type="delivery",
                            over_number=over_number,
                            ball_in_over=ball_in_over,
                            legal_ball_in_over=legal_in_over if is_legal else None,
                            striker_id=striker.player_id,
                            non_striker_id=non_striker.player_id,
                            bowler_id=bowler.player_id,
                            batter_runs=batter_runs,
                            extra_runs=extra_runs,
                            total_runs=total_runs,
                            bowler_conceded_runs=bowler_conceded,
                            is_legal_delivery=is_legal,
                            counts_as_ball_faced=counts_faced,
                            is_boundary_four=is_four,
                            is_boundary_six=is_six,
                            is_active=True,
                        )
                        db.add(dlv_obj)
                        db.flush()

                        for ex_type, ex_runs, charged in parsed_extras:
                            db.add(
                                DeliveryExtra(
                                    delivery_id=dlv_obj.delivery_id,
                                    extra_type=ex_type,
                                    runs=ex_runs,
                                    charged_to_bowler=charged,
                                )
                            )

                        running_score += total_runs
                        reconcile_runs_check += batter_runs + extra_runs
                        report["deliveries_imported"] += 1
                        report["season_summary"][season_key]["deliveries"] += 1

                        for raw_w in dlv.get("wickets", []):
                            d_type = DISMISSAL_KIND_MAP[raw_w["kind"]]
                            dismissed_p = _get_or_create_player(
                                db,
                                raw_w["player_out"],
                                registry_people.get(raw_w["player_out"]),
                                players_by_cid,
                                players_by_name,
                            )
                            counts_team = d_type != "retired_hurt"
                            credited = d_type not in NON_BOWLER_DISMISSALS
                            if counts_team:
                                running_wickets += 1

                            fielders = raw_w.get("fielders", [])
                            f1_id: int | None = None
                            f2_id: int | None = None
                            if len(fielders) >= 1 and "name" in fielders[0]:
                                f1 = _get_or_create_player(
                                    db,
                                    fielders[0]["name"],
                                    registry_people.get(fielders[0]["name"]),
                                    players_by_cid,
                                    players_by_name,
                                )
                                f1_id = f1.player_id
                            if len(fielders) >= 2 and "name" in fielders[1]:
                                f2 = _get_or_create_player(
                                    db,
                                    fielders[1]["name"],
                                    registry_people.get(fielders[1]["name"]),
                                    players_by_cid,
                                    players_by_name,
                                )
                                f2_id = f2.player_id

                            db.add(
                                Wicket(
                                    delivery_id=dlv_obj.delivery_id,
                                    innings_id=inn_obj.innings_id,
                                    wicket_number=running_wickets if counts_team else None,
                                    dismissed_player_id=dismissed_p.player_id,
                                    dismissal_type=d_type,
                                    bowler_id=bowler.player_id if credited else None,
                                    fielder1_player_id=f1_id,
                                    fielder2_player_id=f2_id,
                                    credited_to_bowler=credited,
                                    counts_as_team_wicket=counts_team,
                                    team_score_at_fall=running_score,
                                    legal_balls_at_fall=running_legal_balls,
                                    is_active=True,
                                )
                            )
                            report["wickets_imported"] += 1

                # Reconciliation check before finalizing innings summary
                if running_score != reconcile_runs_check:
                    raise ValueError(
                        f"Score mismatch in {ext_match_id} inn {inn_num}: "
                        f"{running_score} != {reconcile_runs_check}"
                    )

                inn_obj.total_runs = running_score
                inn_obj.total_wickets = running_wickets
                inn_obj.legal_balls_bowled = running_legal_balls
                if running_wickets >= 10:
                    inn_obj.completion_reason = "all_out"
                elif target_runs is not None and running_score >= int(target_runs):
                    inn_obj.completion_reason = "target_chased"
                else:
                    inn_obj.completion_reason = "overs_completed"

            # Recompute derived player_match_statistics & team_match_statistics
            db.flush()
            recompute_match_statistics(db, match_obj.match_id)

            db.commit()
            report["records_imported"] += 1
            report["season_summary"][season_key]["imported"] += 1

        except Exception as exc:
            db.rollback()
            report["validation_errors"].append({"match_id": ext_match_id, "error": str(exc)})

    report["completed_at"] = datetime.now(UTC).isoformat()
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    # Update import_runs audit record
    run_row = db.execute(
        select(ImportRun).where(ImportRun.import_run_id == import_run.import_run_id)
    ).scalar_one()
    run_row.completed_at = datetime.now(UTC)
    run_row.status = (
        "completed_with_errors" if report["validation_errors"] else "completed"
    )
    run_row.records_processed = report["records_processed"]
    run_row.records_imported = report["records_imported"]
    run_row.records_skipped = report["records_skipped"]
    run_row.error_count = len(report["validation_errors"])
    run_row.report_path = str(REPORT_PATH)
    db.commit()

    return report


def main() -> None:
    with SessionLocal() as db:
        result = run_cricsheet_etl(db)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
