"""FastAPI WebSocket live match broadcast manager and `/ws/matches/{match_id}` endpoint.

PostgreSQL remains the Single Source of Truth:
1. Scorer commits a delivery/correction/void inside a PostgreSQL transaction.
2. Backend reads the committed scorecard snapshot and broadcasts it to all
   WebSocket viewers subscribed to `match_id`.
3. Connecting or reconnecting clients immediately receive a full `scorecard_snapshot`
   so dropped connections heal cleanly without duplicate or missed balls.
"""

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.core.exceptions import APIError
from app.database.session import get_db
from app.repositories.scorecard_repo import get_match_scorecard


class MatchConnectionManager:
    """In-memory pub/sub manager mapping `match_id` -> connected WebSocket clients."""

    def __init__(self) -> None:
        self._connections: dict[int, set[WebSocket]] = defaultdict(set)

    async def connect(self, match_id: int, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[match_id].add(websocket)

    def disconnect(self, match_id: int, websocket: WebSocket) -> None:
        conns = self._connections.get(match_id)
        if conns is not None:
            conns.discard(websocket)
            if not conns:
                self._connections.pop(match_id, None)

    async def broadcast_event(
        self,
        match_id: int,
        event: str,
        payload: dict[str, Any],
        state_version: int = 0,
    ) -> None:
        """Broadcast a JSON event to all active viewers of `match_id`, pruning dead sockets."""
        conns = list(self._connections.get(match_id, ()))
        if not conns:
            return

        message = jsonable_encoder(
            {
                "event": event,
                "match_id": match_id,
                "state_version": state_version,
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "payload": payload,
            }
        )

        dead: list[WebSocket] = []
        for ws in conns:
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)

        for ws in dead:
            self.disconnect(match_id, ws)

    def active_viewer_count(self, match_id: int) -> int:
        return len(self._connections.get(match_id, ()))


ws_manager = MatchConnectionManager()
router = APIRouter(tags=["Live WebSockets"])


async def broadcast_committed_scorecard(
    db: Session,
    match_id: int,
    event: str,
    extra_payload: dict[str, Any] | None = None,
) -> None:
    """Read freshly committed scorecard from PostgreSQL and push to all live viewers."""
    if ws_manager.active_viewer_count(match_id) == 0:
        return
    scorecard = get_match_scorecard(db, match_id)
    state_version = scorecard.live_state.state_version if scorecard.live_state else 0
    payload: dict[str, Any] = {"scorecard": scorecard.model_dump(mode="json")}
    if extra_payload:
        payload.update(extra_payload)
    await ws_manager.broadcast_event(
        match_id=match_id,
        event=event,
        payload=payload,
        state_version=state_version,
    )


@router.websocket("/ws/matches/{match_id}")
async def live_match_websocket(
    websocket: WebSocket,
    match_id: int,
    db: Session = Depends(get_db),
) -> None:
    """Subscribe to live database-backed score updates for a match."""
    await ws_manager.connect(match_id, websocket)
    try:
        # Immediately hydrate client with latest committed DB snapshot
        try:
            scorecard = get_match_scorecard(db, match_id)
            state_version = scorecard.live_state.state_version if scorecard.live_state else 0
            await websocket.send_json(
                jsonable_encoder(
                    {
                        "event": "scorecard_snapshot",
                        "match_id": match_id,
                        "state_version": state_version,
                        "timestamp_utc": datetime.now(UTC).isoformat(),
                        "payload": {"scorecard": scorecard.model_dump(mode="json")},
                    }
                )
            )
        except APIError as exc:
            await websocket.send_json(
                {"event": "error", "code": exc.code, "message": exc.message}
            )
            await websocket.close(code=1008)
            return

        # Keep connection alive and respond to client heartbeats (`ping` -> `pong`)
        while True:
            incoming = await websocket.receive_text()
            if incoming.strip().lower() == "ping":
                await websocket.send_json(
                    {
                        "event": "pong",
                        "match_id": match_id,
                        "timestamp_utc": datetime.now(UTC).isoformat(),
                    }
                )
    except WebSocketDisconnect:
        pass
    finally:
        ws_manager.disconnect(match_id, websocket)
