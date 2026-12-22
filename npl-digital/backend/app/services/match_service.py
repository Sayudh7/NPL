"""Public read services for Match Centre, Player Profiles, Team Squads, Announcements, and Home."""

import math

from fastapi import status
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import APIError
from app.models.match import Match, MatchOfficial, MatchPlayer, Official
from app.models.provenance import DataSource
from app.models.scoring import Innings
from app.models.stats import Announcement, PlayerMatchStatistic
from app.models.tournament import Player, Season, SeasonTeam, Team, TeamSquad, Venue
from app.schemas.common import PaginatedResponse, PaginationMeta
from app.schemas.match import (
    AnnouncementOut,
    HomeSummaryOut,
    InningsBrief,
    MatchDetail,
    MatchOfficialOut,
    MatchSummary,
    MatchTeamBrief,
    PlayerCareerStats,
    PlayerDetail,
    PlayerTeamHistoryItem,
    PlayingXIPlayerOut,
    SquadMemberOut,
    TeamFullDetail,
)
from app.schemas.tournament import SeasonOut, TeamRecordSummary, TeamSummary, VenueOut


def format_overs(legal_balls: int) -> str:
    """Format legal balls as cricket overs string (e.g., 99 -> '16.3')."""
    return f"{legal_balls // 6}.{legal_balls % 6}"


def _serialize_match_summary(match: Match) -> MatchSummary:
    innings_briefs = [
        InningsBrief(
            innings_id=inn.innings_id,
            innings_number=inn.innings_number,
            is_super_over=inn.is_super_over,
            batting_team_id=inn.batting_team_id,
            total_runs=inn.total_runs,
            total_wickets=inn.total_wickets,
            legal_balls_bowled=inn.legal_balls_bowled,
            overs_display=format_overs(inn.legal_balls_bowled),
            status=inn.status,
        )
        for inn in sorted(match.innings_list, key=lambda x: x.innings_number)
    ]

    return MatchSummary(
        match_id=match.match_id,
        season_id=match.season_id,
        season_name=match.season.name,
        match_number=match.match_number,
        stage=match.stage,
        status=match.status,
        scheduled_start_utc=match.scheduled_start_utc,
        scheduled_overs=match.scheduled_overs,
        venue=VenueOut.model_validate(match.venue),
        team1=MatchTeamBrief.model_validate(match.team1),
        team2=MatchTeamBrief.model_validate(match.team2),
        toss_winner_team_id=match.toss_winner_team_id,
        toss_decision=match.toss_decision,
        winner_team_id=match.winner_team_id,
        result_type=match.result_type,
        result_summary=match.result_summary,
        provenance_status=match.provenance_status,
        innings_scores=innings_briefs,
    )


def list_matches(
    db: Session,
    *,
    season_id: int | None = None,
    category: str | None = None,
    team_id: int | None = None,
    stage: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedResponse[MatchSummary]:
    """List matches with Match Centre category filtering (live / upcoming / completed)."""
    filters = []
    if season_id is not None:
        filters.append(Match.season_id == season_id)
    if team_id is not None:
        filters.append(or_(Match.team1_id == team_id, Match.team2_id == team_id))
    if stage:
        filters.append(Match.stage == stage)
    if category == "live":
        filters.append(Match.status.in_(["live", "innings_break", "toss"]))
    elif category == "upcoming":
        filters.append(Match.status == "scheduled")
    elif category == "completed":
        filters.append(Match.status.in_(["completed", "no_result", "abandoned"]))

    count_stmt = select(func.count(Match.match_id)).where(*filters)
    total_items = int(db.execute(count_stmt).scalar_one())
    total_pages = max(1, math.ceil(total_items / page_size)) if total_items > 0 else 0

    order_col = (
        Match.scheduled_start_utc.asc()
        if category == "upcoming"
        else Match.scheduled_start_utc.desc()
    )

    stmt = (
        select(Match)
        .options(
            joinedload(Match.season),
            joinedload(Match.venue),
            joinedload(Match.team1),
            joinedload(Match.team2),
            joinedload(Match.innings_list),
        )
        .where(*filters)
        .order_by(order_col, Match.match_number.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    matches = db.execute(stmt).unique().scalars().all()

    return PaginatedResponse[MatchSummary](
        items=[_serialize_match_summary(m) for m in matches],
        meta=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


def get_match_detail(db: Session, match_id: int) -> MatchDetail:
    """Return full match metadata, Playing XI for both teams, officials, and provenance."""
    stmt = (
        select(Match)
        .options(
            joinedload(Match.season),
            joinedload(Match.venue),
            joinedload(Match.team1),
            joinedload(Match.team2),
            joinedload(Match.innings_list),
        )
        .where(Match.match_id == match_id)
    )
    match = db.execute(stmt).unique().scalar_one_or_none()
    if match is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match with id {match_id} was not found.",
        )

    source = db.execute(
        select(DataSource).where(DataSource.data_source_id == match.data_source_id)
    ).scalar_one()

    pom_name: str | None = None
    if match.player_of_match_id is not None:
        pom_name = db.execute(
            select(Player.full_name).where(Player.player_id == match.player_of_match_id)
        ).scalar_one_or_none()

    xi_rows = db.execute(
        select(MatchPlayer, Player)
        .join(Player, Player.player_id == MatchPlayer.player_id)
        .where(MatchPlayer.match_id == match_id, MatchPlayer.is_playing_xi.is_(True))
        .order_by(MatchPlayer.batting_position.asc().nulls_last(), Player.full_name.asc())
    ).all()

    team1_xi: list[PlayingXIPlayerOut] = []
    team2_xi: list[PlayingXIPlayerOut] = []
    for mp, player in xi_rows:
        entry = PlayingXIPlayerOut(
            player_id=player.player_id,
            team_id=mp.team_id,
            full_name=player.full_name,
            playing_role=player.playing_role,
            is_captain=mp.is_captain,
            is_wicketkeeper=mp.is_wicketkeeper,
            batting_position=mp.batting_position,
            is_substitute=mp.is_substitute,
        )
        if mp.team_id == match.team1_id:
            team1_xi.append(entry)
        elif mp.team_id == match.team2_id:
            team2_xi.append(entry)

    official_rows = db.execute(
        select(MatchOfficial, Official)
        .join(Official, Official.official_id == MatchOfficial.official_id)
        .where(MatchOfficial.match_id == match_id)
        .order_by(MatchOfficial.role.asc(), Official.full_name.asc())
    ).all()
    officials = [
        MatchOfficialOut(
            official_id=off.official_id,
            full_name=off.full_name,
            role=mo.role,
        )
        for mo, off in official_rows
    ]

    summary = _serialize_match_summary(match)
    return MatchDetail(
        **summary.model_dump(),
        player_of_match_id=match.player_of_match_id,
        player_of_match_name=pom_name,
        data_source_name=source.name,
        team1_playing_xi=team1_xi,
        team2_playing_xi=team2_xi,
        officials=officials,
    )


def get_player_detail(db: Session, player_id: int, season_id: int | None = None) -> PlayerDetail:
    """Return player profile, seasonal team history, and DB-calculated statistics."""
    player = db.execute(
        select(Player).where(Player.player_id == player_id)
    ).scalar_one_or_none()
    if player is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="PLAYER_NOT_FOUND",
            message=f"Player with id {player_id} was not found.",
        )

    # Team history across seasons
    history_rows = db.execute(
        select(TeamSquad, SeasonTeam, Season, Team)
        .join(SeasonTeam, SeasonTeam.season_team_id == TeamSquad.season_team_id)
        .join(Season, Season.season_id == SeasonTeam.season_id)
        .join(Team, Team.team_id == SeasonTeam.team_id)
        .where(TeamSquad.player_id == player_id)
        .order_by(Season.year.desc())
    ).all()

    team_history = [
        PlayerTeamHistoryItem(
            season_id=season.season_id,
            season_name=season.name,
            season_year=season.year,
            team_id=team.team_id,
            team_name=team.name,
            team_short_name=team.short_name,
            jersey_number=ts.jersey_number,
            acquisition_type=ts.acquisition_type,
        )
        for ts, _st, season, team in history_rows
    ]
    current_team = (
        TeamSummary.model_validate(history_rows[0][3]) if history_rows else None
    )

    # Aggregate statistics from player_match_statistics (excluding super overs)
    stat_filters = [
        PlayerMatchStatistic.player_id == player_id,
        PlayerMatchStatistic.is_super_over.is_(False),
    ]
    stats_stmt = select(PlayerMatchStatistic).join(
        Match, Match.match_id == PlayerMatchStatistic.match_id
    )
    if season_id is not None:
        stat_filters.append(Match.season_id == season_id)

    stat_rows = db.execute(stats_stmt.where(*stat_filters)).scalars().all()

    matches_played = len(stat_rows)
    innings_batted = sum(1 for r in stat_rows if r.balls_faced > 0 or r.is_dismissed)
    runs = sum(r.runs_scored for r in stat_rows)
    balls_faced = sum(r.balls_faced for r in stat_rows)
    highest_score = max((r.runs_scored for r in stat_rows), default=0)
    fours = sum(r.fours for r in stat_rows)
    sixes = sum(r.sixes for r in stat_rows)
    fifties = sum(1 for r in stat_rows if 50 <= r.runs_scored < 100)
    hundreds = sum(1 for r in stat_rows if r.runs_scored >= 100)
    dismissals = sum(1 for r in stat_rows if r.is_dismissed)

    batting_avg = round(runs / dismissals, 2) if dismissals > 0 else float(runs)
    strike_rate = round((runs * 100.0) / balls_faced, 2) if balls_faced > 0 else 0.0

    balls_bowled = sum(r.balls_bowled for r in stat_rows)
    runs_conceded = sum(r.runs_conceded for r in stat_rows)
    wickets = sum(r.wickets_taken for r in stat_rows)
    maidens = sum(r.maidens for r in stat_rows)
    economy = round((runs_conceded * 6.0) / balls_bowled, 2) if balls_bowled > 0 else 0.0

    bowling_spells = [r for r in stat_rows if r.balls_bowled > 0]
    best_figures = "-"
    if bowling_spells:
        best = max(bowling_spells, key=lambda r: (r.wickets_taken, -r.runs_conceded))
        best_figures = f"{best.wickets_taken}/{best.runs_conceded}"

    return PlayerDetail(
        player_id=player.player_id,
        full_name=player.full_name,
        short_name=player.short_name,
        date_of_birth=player.date_of_birth,
        nationality=player.nationality,
        playing_role=player.playing_role,
        batting_style=player.batting_style,
        bowling_style=player.bowling_style,
        photo_url=player.photo_url,
        bio=player.bio,
        current_team=current_team,
        stats=PlayerCareerStats(
            matches_played=matches_played,
            innings_batted=innings_batted,
            runs=runs,
            balls_faced=balls_faced,
            highest_score=highest_score,
            fours=fours,
            sixes=sixes,
            fifties=fifties,
            hundreds=hundreds,
            batting_average=batting_avg,
            strike_rate=strike_rate,
            balls_bowled=balls_bowled,
            overs_bowled=format_overs(balls_bowled),
            runs_conceded=runs_conceded,
            wickets=wickets,
            maidens=maidens,
            bowling_economy=economy,
            best_bowling_figures=best_figures,
        ),
        team_history=team_history,
    )


def get_team_full_detail(
    db: Session, team_id: int, season_id: int | None = None
) -> TeamFullDetail:
    """Return franchise details, match record, captain, coach, and seasonal squad."""
    team = db.execute(select(Team).where(Team.team_id == team_id)).scalar_one_or_none()
    if team is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="TEAM_NOT_FOUND",
            message=f"Team with id {team_id} was not found.",
        )

    rec_filters = [
        or_(Match.team1_id == team_id, Match.team2_id == team_id),
        Match.status.in_(["completed", "no_result", "abandoned"]),
    ]
    if season_id is not None:
        rec_filters.append(Match.season_id == season_id)

    rec = db.execute(
        select(
            func.count(Match.match_id).label("matches_played"),
            func.coalesce(
                func.sum(case((Match.winner_team_id == team_id, 1), else_=0)), 0
            ).label("wins"),
            func.coalesce(
                func.sum(
                    case(
                        (
                            (Match.winner_team_id.is_not(None))
                            & (Match.winner_team_id != team_id),
                            1,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("losses"),
            func.coalesce(
                func.sum(case((Match.result_type.in_(["no_result", "abandoned"]), 1), else_=0)),
                0,
            ).label("no_results"),
        ).where(*rec_filters)
    ).one()

    # Resolve target season_team (explicit season_id or most recent season)
    st_stmt = (
        select(SeasonTeam, Season)
        .join(Season, Season.season_id == SeasonTeam.season_id)
        .where(SeasonTeam.team_id == team_id)
        .order_by(Season.year.desc())
    )
    if season_id is not None:
        st_stmt = st_stmt.where(SeasonTeam.season_id == season_id)
    st_row = db.execute(st_stmt.limit(1)).first()

    captain_name: str | None = None
    head_coach: str | None = None
    resolved_season_id: int | None = None
    resolved_season_name: str | None = None
    squad: list[SquadMemberOut] = []

    if st_row is not None:
        season_team, season = st_row
        resolved_season_id = season.season_id
        resolved_season_name = season.name
        head_coach = season_team.head_coach
        if season_team.captain_player_id is not None:
            captain_name = db.execute(
                select(Player.full_name).where(Player.player_id == season_team.captain_player_id)
            ).scalar_one_or_none()

        squad_rows = db.execute(
            select(TeamSquad, Player)
            .join(Player, Player.player_id == TeamSquad.player_id)
            .where(
                TeamSquad.season_team_id == season_team.season_team_id,
                TeamSquad.is_active_in_squad.is_(True),
            )
            .order_by(Player.full_name.asc())
        ).all()

        squad = [
            SquadMemberOut(
                squad_id=ts.squad_id,
                player_id=p.player_id,
                full_name=p.full_name,
                nationality=p.nationality,
                playing_role=p.playing_role,
                batting_style=p.batting_style,
                bowling_style=p.bowling_style,
                jersey_number=ts.jersey_number,
                acquisition_type=ts.acquisition_type,
                is_overseas=ts.is_overseas,
                is_captain=(p.player_id == season_team.captain_player_id),
            )
            for ts, p in squad_rows
        ]

    summary = TeamSummary.model_validate(team)
    return TeamFullDetail(
        **summary.model_dump(),
        record=TeamRecordSummary(
            matches_played=int(rec.matches_played or 0),
            wins=int(rec.wins or 0),
            losses=int(rec.losses or 0),
            no_results=int(rec.no_results or 0),
        ),
        season_id=resolved_season_id,
        season_name=resolved_season_name,
        captain_name=captain_name,
        head_coach=head_coach,
        squad=squad,
    )


def list_public_announcements(
    db: Session,
    *,
    season_id: int | None = None,
    category: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> PaginatedResponse[AnnouncementOut]:
    """List published tournament announcements and news."""
    filters = [Announcement.is_published.is_(True)]
    if season_id is not None:
        filters.append(Announcement.season_id == season_id)
    if category:
        filters.append(Announcement.category == category)

    total_items = int(
        db.execute(select(func.count(Announcement.announcement_id)).where(*filters)).scalar_one()
    )
    total_pages = max(1, math.ceil(total_items / page_size)) if total_items > 0 else 0

    rows = (
        db.execute(
            select(Announcement)
            .where(*filters)
            .order_by(Announcement.published_at.desc().nulls_last(), Announcement.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return PaginatedResponse[AnnouncementOut](
        items=[AnnouncementOut.model_validate(r) for r in rows],
        meta=PaginationMeta(
            page=page,
            page_size=page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )


def get_home_summary(db: Session, season_id: int | None = None) -> HomeSummaryOut:
    """Assemble live, dynamic homepage payload directly from PostgreSQL."""
    if season_id is not None:
        active_season = db.execute(
            select(Season).where(Season.season_id == season_id)
        ).scalar_one_or_none()
    else:
        active_season = db.execute(
            select(Season).order_by(Season.year.desc()).limit(1)
        ).scalar_one_or_none()

    target_season_id = active_season.season_id if active_season else None

    live_matches = list_matches(
        db, season_id=target_season_id, category="live", page=1, page_size=4
    ).items
    upcoming_matches = list_matches(
        db, season_id=target_season_id, category="upcoming", page=1, page_size=4
    ).items
    recent_results = list_matches(
        db, season_id=target_season_id, category="completed", page=1, page_size=4
    ).items
    teams = [
        TeamSummary.model_validate(t)
        for t in db.execute(
            select(Team).where(Team.is_active.is_(True)).order_by(Team.name.asc())
        )
        .scalars()
        .all()
    ]
    announcements = list_public_announcements(
        db, season_id=target_season_id, page=1, page_size=4
    ).items

    counts = {
        "seasons": int(db.execute(select(func.count(Season.season_id))).scalar_one()),
        "teams": len(teams),
        "players": int(db.execute(select(func.count(Player.player_id))).scalar_one()),
        "matches": int(db.execute(select(func.count(Match.match_id))).scalar_one()),
        "venues": int(db.execute(select(func.count(Venue.venue_id))).scalar_one()),
        "innings": int(db.execute(select(func.count(Innings.innings_id))).scalar_one()),
    }

    return HomeSummaryOut(
        active_season=SeasonOut.model_validate(active_season) if active_season else None,
        live_matches=live_matches,
        upcoming_matches=upcoming_matches,
        recent_results=recent_results,
        teams=teams,
        announcements=announcements,
        counts=counts,
    )
