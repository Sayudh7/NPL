"""Transactional Ball-by-Ball Scoring Service backed by PostgreSQL row locking & audit logs."""

from datetime import UTC, datetime
from typing import Any

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import APIError
from app.models.auth import User
from app.models.match import Match, MatchScorer
from app.models.scoring import Delivery, DeliveryAuditLog, DeliveryExtra, Innings, Wicket
from app.schemas.match import MatchDetail, MatchSummary
from app.schemas.scoring import (
    AuditLogOut,
    CompleteInningsRequest,
    CompleteMatchRequest,
    CorrectDeliveryRequest,
    DeliveryActionResponse,
    DLSRevisionRequest,
    RecordDeliveryRequest,
    StartInningsRequest,
    TossRequest,
    VoidDeliveryRequest,
)
from app.scoring.rules import (
    DeliveryInput,
    ExtraInput,
    InningsSnapshot,
    ScoringRuleError,
    WicketInput,
    evaluate_delivery,
    max_wickets_for_innings,
)
from app.services.match_service import _serialize_match_summary, format_overs, get_match_detail
from app.services.stats_recompute_service import recompute_match_statistics


def _serialize_delivery_audit(dlv: Delivery) -> dict[str, Any]:
    """Snapshot a delivery's fields into a JSON-serializable audit dictionary."""
    return {
        "delivery_id": dlv.delivery_id,
        "innings_sequence": dlv.innings_sequence,
        "over_number": dlv.over_number,
        "ball_in_over": dlv.ball_in_over,
        "legal_ball_in_over": dlv.legal_ball_in_over,
        "striker_id": dlv.striker_id,
        "non_striker_id": dlv.non_striker_id,
        "bowler_id": dlv.bowler_id,
        "batter_runs": dlv.batter_runs,
        "extra_runs": dlv.extra_runs,
        "total_runs": dlv.total_runs,
        "bowler_conceded_runs": dlv.bowler_conceded_runs,
        "is_legal_delivery": dlv.is_legal_delivery,
        "counts_as_ball_faced": dlv.counts_as_ball_faced,
        "is_active": dlv.is_active,
        "extras": [{"extra_type": e.extra_type, "runs": e.runs} for e in dlv.extras],
        "wickets": [
            {
                "dismissed_player_id": w.dismissed_player_id,
                "dismissal_type": w.dismissal_type,
                "credited_to_bowler": w.credited_to_bowler,
                "counts_as_team_wicket": w.counts_as_team_wicket,
            }
            for w in dlv.wickets
            if w.is_active
        ],
    }


def _build_snapshot_from_db(db: Session, inn: Innings) -> InningsSnapshot:
    """Derive exact pre-delivery InningsSnapshot from active DB rows."""
    active_deliveries = (
        db.execute(
            select(Delivery)
            .where(Delivery.innings_id == inn.innings_id, Delivery.is_active.is_(True))
            .order_by(Delivery.innings_sequence.asc())
        )
        .scalars()
        .all()
    )

    dismissed_ids = frozenset(
        db.execute(
            select(Wicket.dismissed_player_id).where(
                Wicket.innings_id == inn.innings_id,
                Wicket.is_active.is_(True),
                Wicket.counts_as_team_wicket.is_(True),
            )
        )
        .scalars()
        .all()
    )

    if not active_deliveries:
        return InningsSnapshot(
            total_runs=0,
            total_wickets=0,
            legal_balls_bowled=0,
            max_legal_balls=inn.max_legal_balls,
            is_super_over=inn.is_super_over,
            target_runs=inn.target_runs,
            current_over_number=1,
            current_over_ball_count=0,
            current_over_legal_balls=0,
            current_over_bowler_id=None,
            previous_over_bowler_id=None,
            dismissed_player_ids=dismissed_ids,
        )

    last_over_num = active_deliveries[-1].over_number
    last_over_dlvs = [d for d in active_deliveries if d.over_number == last_over_num]
    last_over_legal = sum(1 for d in last_over_dlvs if d.is_legal_delivery)

    if last_over_legal >= 6:
        current_over_number = last_over_num + 1
        current_over_ball_count = 0
        current_over_legal_balls = 0
        current_over_bowler_id = None
        previous_over_bowler_id = last_over_dlvs[-1].bowler_id
    else:
        current_over_number = last_over_num
        current_over_ball_count = len(last_over_dlvs)
        current_over_legal_balls = last_over_legal
        current_over_bowler_id = last_over_dlvs[-1].bowler_id
        prev_dlvs = [d for d in active_deliveries if d.over_number == last_over_num - 1]
        previous_over_bowler_id = prev_dlvs[-1].bowler_id if prev_dlvs else None

    return InningsSnapshot(
        total_runs=inn.total_runs,
        total_wickets=inn.total_wickets,
        legal_balls_bowled=inn.legal_balls_bowled,
        max_legal_balls=inn.max_legal_balls,
        is_super_over=inn.is_super_over,
        target_runs=inn.target_runs,
        current_over_number=current_over_number,
        current_over_ball_count=current_over_ball_count,
        current_over_legal_balls=current_over_legal_balls,
        current_over_bowler_id=current_over_bowler_id,
        previous_over_bowler_id=previous_over_bowler_id,
        dismissed_player_ids=dismissed_ids,
    )


def _replay_innings_totals(db: Session, inn: Innings) -> None:
    """Deterministically recompute running innings totals, FOW snapshots, and completion state."""
    active_deliveries = (
        db.execute(
            select(Delivery)
            .options(joinedload(Delivery.wickets))
            .where(Delivery.innings_id == inn.innings_id, Delivery.is_active.is_(True))
            .order_by(Delivery.innings_sequence.asc())
        )
        .unique()
        .scalars()
        .all()
    )

    running_runs = 0
    running_wickets = 0
    running_legal = 0

    for dlv in active_deliveries:
        running_runs += dlv.total_runs
        if dlv.is_legal_delivery:
            running_legal += 1
        for w in dlv.wickets:
            if not w.is_active:
                continue
            if w.counts_as_team_wicket:
                running_wickets += 1
                w.wicket_number = running_wickets
            else:
                w.wicket_number = None
            w.team_score_at_fall = running_runs
            w.legal_balls_at_fall = running_legal

    inn.total_runs = running_runs
    inn.total_wickets = running_wickets
    inn.legal_balls_bowled = running_legal
    inn.state_version += 1

    max_w = max_wickets_for_innings(inn.is_super_over)
    if inn.target_runs is not None and running_runs >= inn.target_runs:
        inn.status = "completed"
        inn.completion_reason = "target_chased"
        inn.ended_at = datetime.now(UTC)
    elif running_wickets >= max_w:
        inn.status = "completed"
        inn.completion_reason = "all_out"
        inn.ended_at = datetime.now(UTC)
    elif running_legal >= inn.max_legal_balls:
        inn.status = "completed"
        inn.completion_reason = "overs_completed"
        inn.ended_at = datetime.now(UTC)
    elif inn.status == "completed":
        # A correction/void reopened an innings that had not actually reached completion
        inn.status = "in_progress"
        inn.completion_reason = None
        inn.ended_at = None


def list_scorer_matches(db: Session, user: User) -> list[MatchSummary]:
    """List matches assigned to the scorer (or all non-archived matches for admin)."""
    stmt = (
        select(Match)
        .options(
            joinedload(Match.season),
            joinedload(Match.venue),
            joinedload(Match.team1),
            joinedload(Match.team2),
            joinedload(Match.innings_list),
        )
        .order_by(Match.scheduled_start_utc.desc())
    )
    if user.role.name != "admin":
        stmt = stmt.join(MatchScorer, MatchScorer.match_id == Match.match_id).where(
            MatchScorer.user_id == user.user_id
        )
    else:
        stmt = stmt.limit(50)

    matches = db.execute(stmt).unique().scalars().all()
    return [_serialize_match_summary(m) for m in matches]


def record_toss(db: Session, match_id: int, payload: TossRequest) -> MatchDetail:
    match = db.execute(select(Match).where(Match.match_id == match_id)).scalar_one_or_none()
    if match is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match {match_id} not found.",
        )
    if payload.toss_winner_team_id not in (match.team1_id, match.team2_id):
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_TOSS_WINNER",
            message="Toss winner must be one of the two participating teams.",
        )

    match.toss_winner_team_id = payload.toss_winner_team_id
    match.toss_decision = payload.toss_decision
    if match.status == "scheduled":
        match.status = "toss"
    db.commit()
    return get_match_detail(db, match_id)


def start_innings(
    db: Session, match_id: int, payload: StartInningsRequest
) -> dict[str, Any]:
    match = db.execute(
        select(Match).where(Match.match_id == match_id).with_for_update()
    ).scalar_one_or_none()
    if match is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="MATCH_NOT_FOUND",
            message=f"Match {match_id} not found.",
        )

    if {payload.batting_team_id, payload.bowling_team_id} != {match.team1_id, match.team2_id}:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="INVALID_INNINGS_TEAMS",
            message="Batting and bowling teams must match the two teams in this fixture.",
        )
    if payload.striker_id == payload.non_striker_id:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code="IDENTICAL_BATTERS",
            message="Opening striker and non-striker must be different players.",
        )

    existing_live = db.execute(
        select(Innings).where(Innings.match_id == match_id, Innings.status == "in_progress")
    ).scalar_one_or_none()
    if existing_live is not None:
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            code="INNINGS_ALREADY_LIVE",
            message="Complete the current live innings before starting a new innings.",
        )

    existing_innings = (
        db.execute(
            select(Innings)
            .where(Innings.match_id == match_id)
            .order_by(Innings.innings_number.asc())
        )
        .scalars()
        .all()
    )
    next_num = (existing_innings[-1].innings_number + 1) if existing_innings else 1

    # Auto-derive target for 2nd innings (or 2nd Super Over innings) if not explicitly passed
    target_runs = payload.target_runs
    if target_runs is None and next_num % 2 == 0 and existing_innings:
        target_runs = existing_innings[-1].total_runs + 1

    max_legal_balls = payload.max_legal_balls
    if max_legal_balls is None:
        max_legal_balls = 6 if payload.is_super_over else match.scheduled_overs * 6

    inn = Innings(
        match_id=match_id,
        innings_number=next_num,
        is_super_over=payload.is_super_over,
        batting_team_id=payload.batting_team_id,
        bowling_team_id=payload.bowling_team_id,
        max_legal_balls=max_legal_balls,
        target_runs=target_runs,
        status="in_progress",
        current_striker_id=payload.striker_id,
        current_non_striker_id=payload.non_striker_id,
        current_bowler_id=payload.bowler_id,
        state_version=1,
        started_at=datetime.now(UTC),
    )
    db.add(inn)
    match.status = "live"
    db.commit()
    db.refresh(inn)

    return {
        "innings_id": inn.innings_id,
        "match_id": match_id,
        "innings_number": inn.innings_number,
        "is_super_over": inn.is_super_over,
        "max_legal_balls": inn.max_legal_balls,
        "target_runs": inn.target_runs,
        "status": inn.status,
    }


def record_delivery(
    db: Session,
    match_id: int,
    payload: RecordDeliveryRequest,
    *,
    scorer: User,
    idempotency_key: str | None = None,
) -> DeliveryActionResponse:
    """Validate, lock innings row, commit delivery + extras + wicket + audit atomically."""
    # Row-level lock on innings prevents concurrent double-ball corruption
    inn = db.execute(
        select(Innings)
        .where(Innings.innings_id == payload.innings_id, Innings.match_id == match_id)
        .with_for_update()
    ).scalar_one_or_none()
    if inn is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INNINGS_NOT_FOUND",
            message=f"Innings {payload.innings_id} not found for match {match_id}.",
        )

    # Idempotency check (safe retries over unstable mobile connections)
    if idempotency_key:
        existing = db.execute(
            select(Delivery).where(
                Delivery.innings_id == inn.innings_id,
                Delivery.idempotency_key == idempotency_key,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return DeliveryActionResponse(
                delivery_id=existing.delivery_id,
                innings_id=inn.innings_id,
                innings_sequence=existing.innings_sequence,
                over_number=existing.over_number,
                ball_in_over=existing.ball_in_over,
                legal_ball_in_over=existing.legal_ball_in_over,
                total_runs=existing.total_runs,
                is_legal_delivery=existing.is_legal_delivery,
                over_completed=(existing.legal_ball_in_over == 6),
                innings_completed=(inn.status == "completed"),
                completion_reason=inn.completion_reason,
                innings_total_runs=inn.total_runs,
                innings_total_wickets=inn.total_wickets,
                innings_overs_display=format_overs(inn.legal_balls_bowled),
                next_striker_id=inn.current_striker_id,
                next_non_striker_id=inn.current_non_striker_id,
                next_bowler_id=inn.current_bowler_id,
                state_version=inn.state_version,
                idempotent_replay=True,
            )

    if inn.status != "in_progress":
        raise APIError(
            status_code=status.HTTP_409_CONFLICT,
            code="INNINGS_NOT_LIVE",
            message=f"Cannot score delivery because innings status is '{inn.status}'.",
        )

    snapshot = _build_snapshot_from_db(db, inn)
    dlv_input = DeliveryInput(
        striker_id=payload.striker_id,
        non_striker_id=payload.non_striker_id,
        bowler_id=payload.bowler_id,
        batter_runs=payload.batter_runs,
        is_boundary_four=payload.is_boundary_four,
        is_boundary_six=payload.is_boundary_six,
        extras=tuple(ExtraInput(e.extra_type, e.runs) for e in payload.extras),
        wicket=(
            WicketInput(
                dismissed_player_id=payload.wicket.dismissed_player_id,
                dismissal_type=payload.wicket.dismissal_type,
                fielder1_player_id=payload.wicket.fielder1_player_id,
                fielder2_player_id=payload.wicket.fielder2_player_id,
            )
            if payload.wicket is not None
            else None
        ),
        event_type=payload.event_type,
        next_batter_id=payload.next_batter_id,
        next_striker_id=payload.next_striker_id,
    )

    try:
        evaluated = evaluate_delivery(snapshot, dlv_input)
    except ScoringRuleError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
        ) from exc

    max_seq = int(
        db.execute(
            select(func.coalesce(func.max(Delivery.innings_sequence), 0)).where(
                Delivery.innings_id == inn.innings_id, Delivery.is_active.is_(True)
            )
        ).scalar_one()
    )
    next_seq = max_seq + 1

    dlv_row = Delivery(
        innings_id=inn.innings_id,
        innings_sequence=next_seq,
        event_type=payload.event_type,
        over_number=evaluated.over_number,
        ball_in_over=evaluated.ball_in_over,
        legal_ball_in_over=evaluated.legal_ball_in_over,
        striker_id=payload.striker_id,
        non_striker_id=payload.non_striker_id,
        bowler_id=payload.bowler_id,
        batter_runs=evaluated.batter_runs,
        extra_runs=evaluated.extra_runs,
        total_runs=evaluated.total_runs,
        bowler_conceded_runs=evaluated.bowler_conceded_runs,
        is_legal_delivery=evaluated.is_legal_delivery,
        counts_as_ball_faced=evaluated.counts_as_ball_faced,
        is_boundary_four=evaluated.is_boundary_four,
        is_boundary_six=evaluated.is_boundary_six,
        commentary=payload.commentary,
        idempotency_key=idempotency_key,
        is_active=True,
        recorded_by=scorer.user_id,
    )
    db.add(dlv_row)
    db.flush()

    for ex in evaluated.extras:
        db.add(
            DeliveryExtra(
                delivery_id=dlv_row.delivery_id,
                extra_type=ex.extra_type,
                runs=ex.runs,
                charged_to_bowler=ex.charged_to_bowler,
            )
        )

    if evaluated.wicket is not None:
        w = evaluated.wicket
        db.add(
            Wicket(
                delivery_id=dlv_row.delivery_id,
                innings_id=inn.innings_id,
                wicket_number=w.wicket_number,
                dismissed_player_id=w.dismissed_player_id,
                dismissal_type=w.dismissal_type,
                bowler_id=w.bowler_id,
                fielder1_player_id=w.fielder1_player_id,
                fielder2_player_id=w.fielder2_player_id,
                credited_to_bowler=w.credited_to_bowler,
                counts_as_team_wicket=w.counts_as_team_wicket,
                team_score_at_fall=w.team_score_at_fall,
                legal_balls_at_fall=w.legal_balls_at_fall,
                is_active=True,
            )
        )

    db.flush()
    db.refresh(dlv_row)

    # Update innings summary counters atomically
    inn.total_runs = evaluated.new_total_runs
    inn.total_wickets = evaluated.new_total_wickets
    inn.legal_balls_bowled = evaluated.new_legal_balls_bowled
    inn.current_striker_id = evaluated.next_striker_id
    inn.current_non_striker_id = evaluated.next_non_striker_id
    inn.current_bowler_id = evaluated.next_bowler_id
    inn.state_version += 1

    if evaluated.innings_completed:
        inn.status = "completed"
        inn.completion_reason = evaluated.completion_reason
        inn.ended_at = datetime.now(UTC)
        match = db.execute(select(Match).where(Match.match_id == match_id)).scalar_one()
        if inn.innings_number == 1:
            match.status = "innings_break"

    db.add(
        DeliveryAuditLog(
            delivery_id=dlv_row.delivery_id,
            innings_id=inn.innings_id,
            action="create",
            previous_state=None,
            new_state=_serialize_delivery_audit(dlv_row),
            reason=None,
            performed_by=scorer.user_id,
        )
    )

    db.flush()
    recompute_match_statistics(db, match_id)
    db.commit()

    return DeliveryActionResponse(
        delivery_id=dlv_row.delivery_id,
        innings_id=inn.innings_id,
        innings_sequence=dlv_row.innings_sequence,
        over_number=dlv_row.over_number,
        ball_in_over=dlv_row.ball_in_over,
        legal_ball_in_over=dlv_row.legal_ball_in_over,
        total_runs=dlv_row.total_runs,
        is_legal_delivery=dlv_row.is_legal_delivery,
        over_completed=evaluated.over_completed,
        innings_completed=evaluated.innings_completed,
        completion_reason=evaluated.completion_reason,
        innings_total_runs=inn.total_runs,
        innings_total_wickets=inn.total_wickets,
        innings_overs_display=format_overs(inn.legal_balls_bowled),
        next_striker_id=inn.current_striker_id,
        next_non_striker_id=inn.current_non_striker_id,
        next_bowler_id=inn.current_bowler_id,
        state_version=inn.state_version,
    )


def correct_delivery(
    db: Session,
    match_id: int,
    delivery_id: int,
    payload: CorrectDeliveryRequest,
    *,
    scorer: User,
) -> DeliveryActionResponse:
    """Controlled scorer correction with immutable audit trail and full innings replay."""
    dlv = (
        db.execute(
            select(Delivery)
            .options(joinedload(Delivery.extras), joinedload(Delivery.wickets))
            .where(Delivery.delivery_id == delivery_id, Delivery.is_active.is_(True))
        )
        .unique()
        .scalar_one_or_none()
    )
    if dlv is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="DELIVERY_NOT_FOUND",
            message=f"Active delivery {delivery_id} not found.",
        )

    inn = db.execute(
        select(Innings)
        .where(Innings.innings_id == dlv.innings_id, Innings.match_id == match_id)
        .with_for_update()
    ).scalar_one_or_none()
    if inn is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INNINGS_NOT_FOUND",
            message="Delivery does not belong to this match.",
        )

    before_snapshot = _serialize_delivery_audit(dlv)

    # Validate proposed runs/extras/wicket through MCC rules
    try:
        evaluated = evaluate_delivery(
            InningsSnapshot(
                max_legal_balls=inn.max_legal_balls,
                is_super_over=inn.is_super_over,
                current_over_number=dlv.over_number,
                current_over_ball_count=dlv.ball_in_over - 1,
                current_over_legal_balls=(dlv.legal_ball_in_over - 1)
                if dlv.legal_ball_in_over
                else 0,
            ),
            DeliveryInput(
                striker_id=dlv.striker_id,
                non_striker_id=dlv.non_striker_id,
                bowler_id=dlv.bowler_id,
                batter_runs=payload.batter_runs,
                is_boundary_four=payload.is_boundary_four,
                is_boundary_six=payload.is_boundary_six,
                extras=tuple(ExtraInput(e.extra_type, e.runs) for e in payload.extras),
                wicket=(
                    WicketInput(
                        dismissed_player_id=payload.wicket.dismissed_player_id,
                        dismissal_type=payload.wicket.dismissal_type,
                        fielder1_player_id=payload.wicket.fielder1_player_id,
                        fielder2_player_id=payload.wicket.fielder2_player_id,
                    )
                    if payload.wicket is not None
                    else None
                ),
                event_type=dlv.event_type,
            ),
        )
    except ScoringRuleError as exc:
        raise APIError(
            status_code=status.HTTP_400_BAD_REQUEST,
            code=exc.code,
            message=exc.message,
        ) from exc

    # Update delivery fields
    dlv.batter_runs = evaluated.batter_runs
    dlv.extra_runs = evaluated.extra_runs
    dlv.total_runs = evaluated.total_runs
    dlv.bowler_conceded_runs = evaluated.bowler_conceded_runs
    dlv.is_legal_delivery = evaluated.is_legal_delivery
    dlv.counts_as_ball_faced = evaluated.counts_as_ball_faced
    dlv.legal_ball_in_over = evaluated.legal_ball_in_over
    dlv.is_boundary_four = evaluated.is_boundary_four
    dlv.is_boundary_six = evaluated.is_boundary_six
    if payload.commentary is not None:
        dlv.commentary = payload.commentary

    # Replace extras & wickets atomically
    db.execute(delete(DeliveryExtra).where(DeliveryExtra.delivery_id == dlv.delivery_id))
    for ex in evaluated.extras:
        db.add(
            DeliveryExtra(
                delivery_id=dlv.delivery_id,
                extra_type=ex.extra_type,
                runs=ex.runs,
                charged_to_bowler=ex.charged_to_bowler,
            )
        )

    db.execute(delete(Wicket).where(Wicket.delivery_id == dlv.delivery_id))
    if evaluated.wicket is not None:
        w = evaluated.wicket
        db.add(
            Wicket(
                delivery_id=dlv.delivery_id,
                innings_id=inn.innings_id,
                wicket_number=w.wicket_number,
                dismissed_player_id=w.dismissed_player_id,
                dismissal_type=w.dismissal_type,
                bowler_id=w.bowler_id,
                fielder1_player_id=w.fielder1_player_id,
                fielder2_player_id=w.fielder2_player_id,
                credited_to_bowler=w.credited_to_bowler,
                counts_as_team_wicket=w.counts_as_team_wicket,
                team_score_at_fall=0,  # Recomputed immediately by _replay_innings_totals
                legal_balls_at_fall=0,
                is_active=True,
            )
        )

    db.flush()
    _replay_innings_totals(db, inn)
    db.refresh(dlv)

    db.add(
        DeliveryAuditLog(
            delivery_id=dlv.delivery_id,
            innings_id=inn.innings_id,
            action="correct",
            previous_state=before_snapshot,
            new_state=_serialize_delivery_audit(dlv),
            reason=payload.reason,
            performed_by=scorer.user_id,
        )
    )
    db.flush()
    recompute_match_statistics(db, match_id)
    db.commit()

    return DeliveryActionResponse(
        delivery_id=dlv.delivery_id,
        innings_id=inn.innings_id,
        innings_sequence=dlv.innings_sequence,
        over_number=dlv.over_number,
        ball_in_over=dlv.ball_in_over,
        legal_ball_in_over=dlv.legal_ball_in_over,
        total_runs=dlv.total_runs,
        is_legal_delivery=dlv.is_legal_delivery,
        over_completed=(dlv.legal_ball_in_over == 6),
        innings_completed=(inn.status == "completed"),
        completion_reason=inn.completion_reason,
        innings_total_runs=inn.total_runs,
        innings_total_wickets=inn.total_wickets,
        innings_overs_display=format_overs(inn.legal_balls_bowled),
        next_striker_id=inn.current_striker_id,
        next_non_striker_id=inn.current_non_striker_id,
        next_bowler_id=inn.current_bowler_id,
        state_version=inn.state_version,
    )


def void_delivery(
    db: Session,
    match_id: int,
    delivery_id: int,
    payload: VoidDeliveryRequest,
    *,
    scorer: User,
) -> DeliveryActionResponse:
    """Soft-void an erroneously entered delivery (preserving full audit trail) and replay totals."""
    dlv = (
        db.execute(
            select(Delivery)
            .options(joinedload(Delivery.extras), joinedload(Delivery.wickets))
            .where(Delivery.delivery_id == delivery_id, Delivery.is_active.is_(True))
        )
        .unique()
        .scalar_one_or_none()
    )
    if dlv is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="DELIVERY_NOT_FOUND",
            message=f"Active delivery {delivery_id} not found.",
        )

    inn = db.execute(
        select(Innings)
        .where(Innings.innings_id == dlv.innings_id, Innings.match_id == match_id)
        .with_for_update()
    ).scalar_one_or_none()
    if inn is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INNINGS_NOT_FOUND",
            message="Delivery does not belong to this match.",
        )

    before_snapshot = _serialize_delivery_audit(dlv)
    dlv.is_active = False
    dlv.voided_by = scorer.user_id
    dlv.voided_at = datetime.now(UTC)
    dlv.void_reason = payload.reason
    for w in dlv.wickets:
        w.is_active = False

    db.flush()
    _replay_innings_totals(db, inn)

    db.add(
        DeliveryAuditLog(
            delivery_id=dlv.delivery_id,
            innings_id=inn.innings_id,
            action="void",
            previous_state=before_snapshot,
            new_state={"is_active": False, "void_reason": payload.reason},
            reason=payload.reason,
            performed_by=scorer.user_id,
        )
    )
    db.flush()
    recompute_match_statistics(db, match_id)
    db.commit()

    return DeliveryActionResponse(
        delivery_id=dlv.delivery_id,
        innings_id=inn.innings_id,
        innings_sequence=dlv.innings_sequence,
        over_number=dlv.over_number,
        ball_in_over=dlv.ball_in_over,
        legal_ball_in_over=dlv.legal_ball_in_over,
        total_runs=0,
        is_legal_delivery=False,
        over_completed=False,
        innings_completed=(inn.status == "completed"),
        completion_reason=inn.completion_reason,
        innings_total_runs=inn.total_runs,
        innings_total_wickets=inn.total_wickets,
        innings_overs_display=format_overs(inn.legal_balls_bowled),
        next_striker_id=inn.current_striker_id,
        next_non_striker_id=inn.current_non_striker_id,
        next_bowler_id=inn.current_bowler_id,
        state_version=inn.state_version,
    )


def apply_dls_revision(
    db: Session, match_id: int, innings_id: int, payload: DLSRevisionRequest
) -> dict[str, Any]:
    inn = db.execute(
        select(Innings)
        .where(Innings.innings_id == innings_id, Innings.match_id == match_id)
        .with_for_update()
    ).scalar_one_or_none()
    if inn is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INNINGS_NOT_FOUND",
            message=f"Innings {innings_id} not found for match {match_id}.",
        )
    inn.target_runs = payload.target_runs
    inn.max_legal_balls = payload.max_legal_balls
    inn.is_dls_revised = True
    inn.dls_par_score = payload.dls_par_score
    inn.state_version += 1
    db.flush()
    recompute_match_statistics(db, match_id)
    db.commit()
    return {
        "innings_id": inn.innings_id,
        "target_runs": inn.target_runs,
        "max_legal_balls": inn.max_legal_balls,
        "is_dls_revised": inn.is_dls_revised,
    }


def complete_innings(
    db: Session, match_id: int, innings_id: int, payload: CompleteInningsRequest
) -> dict[str, Any]:
    inn = db.execute(
        select(Innings)
        .where(Innings.innings_id == innings_id, Innings.match_id == match_id)
        .with_for_update()
    ).scalar_one_or_none()
    if inn is None:
        raise APIError(
            status_code=status.HTTP_404_NOT_FOUND,
            code="INNINGS_NOT_FOUND",
            message=f"Innings {innings_id} not found.",
        )
    inn.status = "completed"
    inn.completion_reason = payload.completion_reason
    inn.ended_at = datetime.now(UTC)
    inn.state_version += 1

    match = db.execute(select(Match).where(Match.match_id == match_id)).scalar_one()
    if inn.innings_number == 1 and match.status == "live":
        match.status = "innings_break"

    db.flush()
    recompute_match_statistics(db, match_id)
    db.commit()
    return {
        "innings_id": inn.innings_id,
        "status": inn.status,
        "completion_reason": inn.completion_reason,
    }


def complete_match(
    db: Session, match_id: int, payload: CompleteMatchRequest
) -> MatchDetail:
    match = (
        db.execute(
            select(Match)
            .options(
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
    reg_innings = sorted(
        [i for i in match.innings_list if not i.is_super_over],
        key=lambda x: x.innings_number,
    )
    so_innings = sorted(
        [i for i in match.innings_list if i.is_super_over],
        key=lambda x: x.innings_number,
    )

    if payload.result_type in ("no_result", "abandoned"):
        match.status = payload.result_type
        match.result_type = payload.result_type
        match.winner_team_id = None
        match.win_margin_runs = None
        match.win_margin_wickets = None
        match.result_summary = (
            payload.result_summary or payload.result_type.replace("_", " ").title()
        )
    elif len(reg_innings) >= 2:
        inn1, inn2 = reg_innings[0], reg_innings[1]
        for inn in match.innings_list:
            if inn.status == "in_progress":
                inn.status = "completed"
                inn.ended_at = datetime.now(UTC)

        target_to_beat = (
            (inn2.target_runs - 1)
            if inn2.is_dls_revised and inn2.target_runs
            else inn1.total_runs
        )

        if inn2.total_runs > target_to_beat:
            winner = team_map[inn2.batting_team_id]
            wkts_left = max(1, 10 - inn2.total_wickets)
            match.winner_team_id = winner.team_id
            match.win_margin_wickets = wkts_left
            match.win_margin_runs = None
            match.result_type = "dls" if inn2.is_dls_revised else "normal"
            suffix = " (DLS)" if inn2.is_dls_revised else ""
            match.result_summary = (
                payload.result_summary or f"{winner.name} won by {wkts_left} wickets{suffix}"
            )
        elif target_to_beat > inn2.total_runs:
            winner = team_map[inn1.batting_team_id]
            margin = target_to_beat - inn2.total_runs
            match.winner_team_id = winner.team_id
            match.win_margin_runs = margin
            match.win_margin_wickets = None
            match.result_type = "dls" if inn2.is_dls_revised else "normal"
            suffix = " (DLS)" if inn2.is_dls_revised else ""
            match.result_summary = (
                payload.result_summary or f"{winner.name} won by {margin} runs{suffix}"
            )
        else:
            # Tied in regular innings — check Super Over innings
            if len(so_innings) >= 2:
                so1, so2 = so_innings[-2], so_innings[-1]
                if so2.total_runs > so1.total_runs:
                    winner = team_map[so2.batting_team_id]
                elif so1.total_runs > so2.total_runs:
                    winner = team_map[so1.batting_team_id]
                else:
                    winner = team_map[payload.winner_team_id] if payload.winner_team_id else None
                match.result_type = "super_over"
                match.winner_team_id = winner.team_id if winner else None
                match.result_summary = (
                    payload.result_summary
                    or (f"Match tied ({winner.name} won Super Over)" if winner else "Match tied")
                )
            else:
                match.result_type = payload.result_type or "tie"
                match.winner_team_id = payload.winner_team_id
                match.result_summary = payload.result_summary or "Match tied"
        match.status = "completed"
    else:
        match.status = "completed"
        match.result_type = payload.result_type or "normal"
        match.winner_team_id = payload.winner_team_id
        match.result_summary = payload.result_summary

    if payload.player_of_match_id is not None:
        match.player_of_match_id = payload.player_of_match_id

    db.flush()
    recompute_match_statistics(db, match_id)
    db.commit()
    return get_match_detail(db, match_id)


def list_match_audit_logs(db: Session, match_id: int) -> list[AuditLogOut]:
    rows = db.execute(
        select(DeliveryAuditLog, User.username)
        .join(Innings, Innings.innings_id == DeliveryAuditLog.innings_id)
        .join(User, User.user_id == DeliveryAuditLog.performed_by)
        .where(Innings.match_id == match_id)
        .order_by(DeliveryAuditLog.performed_at.desc())
        .limit(100)
    ).all()
    return [
        AuditLogOut(
            audit_id=log.audit_id,
            delivery_id=log.delivery_id,
            innings_id=log.innings_id,
            action=log.action,
            previous_state=log.previous_state,
            new_state=log.new_state,
            reason=log.reason,
            performed_by=log.performed_by,
            performed_by_username=username,
            performed_at=log.performed_at,
        )
        for log, username in rows
    ]
