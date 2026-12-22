"""Authenticated Scorer & Ball-by-Ball Scoring Engine REST routes with WebSocket broadcast."""

from typing import Any

from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session

from app.api.ws.live_score import broadcast_committed_scorecard
from app.core.dependencies import get_current_user, require_scorer_for_match
from app.database.session import get_db
from app.models.auth import User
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
from app.scoring import service as scoring_service

router = APIRouter(prefix="/scorer", tags=["Ball-by-Ball Scoring Engine"])


@router.get("/matches", response_model=list[MatchSummary])
def scorer_assigned_matches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[MatchSummary]:
    """List matches assigned to the current scorer (all recent matches for admins)."""
    return scoring_service.list_scorer_matches(db, current_user)


@router.post("/matches/{match_id}/toss", response_model=MatchDetail)
async def scorer_record_toss(
    match_id: int,
    payload: TossRequest,
    _scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> MatchDetail:
    result = scoring_service.record_toss(db, match_id, payload)
    await broadcast_committed_scorecard(db, match_id, "match_status_changed")
    return result


@router.post(
    "/matches/{match_id}/innings/start",
    status_code=status.HTTP_201_CREATED,
)
async def scorer_start_innings(
    match_id: int,
    payload: StartInningsRequest,
    _scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    result = scoring_service.start_innings(db, match_id, payload)
    await broadcast_committed_scorecard(db, match_id, "innings_status_changed")
    return result


@router.post(
    "/matches/{match_id}/deliveries",
    response_model=DeliveryActionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def scorer_record_delivery(
    match_id: int,
    payload: RecordDeliveryRequest,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> DeliveryActionResponse:
    """Atomically validate, record, audit a delivery, and broadcast to live viewers."""
    result = scoring_service.record_delivery(
        db,
        match_id,
        payload,
        scorer=scorer,
        idempotency_key=idempotency_key,
    )
    if not result.idempotent_replay:
        await broadcast_committed_scorecard(
            db,
            match_id,
            "delivery_recorded",
            extra_payload={"delivery_action": result.model_dump(mode="json")},
        )
    return result


@router.put(
    "/matches/{match_id}/deliveries/{delivery_id}",
    response_model=DeliveryActionResponse,
)
async def scorer_correct_delivery(
    match_id: int,
    delivery_id: int,
    payload: CorrectDeliveryRequest,
    scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> DeliveryActionResponse:
    """Correct a recorded delivery with mandatory audit reason, replay, and WS broadcast."""
    result = scoring_service.correct_delivery(
        db, match_id, delivery_id, payload, scorer=scorer
    )
    await broadcast_committed_scorecard(
        db,
        match_id,
        "delivery_corrected",
        extra_payload={"delivery_action": result.model_dump(mode="json")},
    )
    return result


@router.post(
    "/matches/{match_id}/deliveries/{delivery_id}/void",
    response_model=DeliveryActionResponse,
)
async def scorer_void_delivery(
    match_id: int,
    delivery_id: int,
    payload: VoidDeliveryRequest,
    scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> DeliveryActionResponse:
    """Soft-void an erroneously entered delivery with audit trail, replay, and WS broadcast."""
    result = scoring_service.void_delivery(db, match_id, delivery_id, payload, scorer=scorer)
    await broadcast_committed_scorecard(
        db,
        match_id,
        "delivery_voided",
        extra_payload={"delivery_action": result.model_dump(mode="json")},
    )
    return result


@router.put("/matches/{match_id}/innings/{innings_id}/dls")
async def scorer_apply_dls(
    match_id: int,
    innings_id: int,
    payload: DLSRevisionRequest,
    _scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    result = scoring_service.apply_dls_revision(db, match_id, innings_id, payload)
    await broadcast_committed_scorecard(db, match_id, "innings_status_changed")
    return result


@router.post("/matches/{match_id}/innings/{innings_id}/complete")
async def scorer_complete_innings(
    match_id: int,
    innings_id: int,
    payload: CompleteInningsRequest,
    _scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    result = scoring_service.complete_innings(db, match_id, innings_id, payload)
    await broadcast_committed_scorecard(db, match_id, "innings_status_changed")
    return result


@router.post("/matches/{match_id}/complete", response_model=MatchDetail)
async def scorer_complete_match(
    match_id: int,
    payload: CompleteMatchRequest,
    _scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> MatchDetail:
    result = scoring_service.complete_match(db, match_id, payload)
    await broadcast_committed_scorecard(db, match_id, "match_status_changed")
    return result


@router.get("/matches/{match_id}/audit-logs", response_model=list[AuditLogOut])
def scorer_audit_logs(
    match_id: int,
    _scorer: User = Depends(require_scorer_for_match),
    db: Session = Depends(get_db),
) -> list[AuditLogOut]:
    return scoring_service.list_match_audit_logs(db, match_id)
