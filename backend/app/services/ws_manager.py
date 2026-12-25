import asyncio
from collections import defaultdict
from typing import Any
from uuid import UUID

from fastapi import WebSocket


class WebSocketManager:
    """Tracks user-scoped authenticated WebSocket connections for live alerts."""

    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, user_id: UUID, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[str(user_id)].add(websocket)

    async def disconnect(self, user_id: UUID, websocket: WebSocket) -> None:
        async with self._lock:
            key = str(user_id)
            if key in self._connections:
                self._connections[key].discard(websocket)
                if not self._connections[key]:
                    del self._connections[key]

    async def broadcast_to_user(self, user_id: UUID, payload: dict[str, Any]) -> bool:
        key = str(user_id)
        async with self._lock:
            sockets = list(self._connections.get(key, ()))
        if not sockets:
            return False
        delivered = False
        stale: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
                delivered = True
            except Exception:
                stale.append(ws)
        if stale:
            async with self._lock:
                for ws in stale:
                    self._connections[key].discard(ws)
        return delivered


ws_manager = WebSocketManager()
