"""Shared WebSocket hub for live events.

Two audiences:
- anonymous/public connections (`/ws/news` without token): receive only
  public broadcast events (collection, new geolocated events, reports).
- authenticated user connections (`?token=`): additionally receive
  user-specific messages (alerts, notifications) via `send_to_user`.
Private notifications are NEVER broadcast to all clients.
"""

import asyncio
from typing import Any, Dict, Set

from fastapi import WebSocket

MAX_CONNECTIONS_PER_USER = 5
WS_PING_SECONDS = 20  # Batch 87: server heartbeat (idle sockets dropped by proxies every ~1-5 min without traffic)


class NewsHub:
    def __init__(self) -> None:
        self._connections: Set[WebSocket] = set()
        self._user_connections: Dict[int, Set[WebSocket]] = {}
        self._lock = asyncio.Lock()

    async def register(self, ws, user_id: int | None = None) -> bool:
        """Returns False when the per-user connection cap is reached."""
        async with self._lock:
            if user_id is not None and len(self._user_connections.get(user_id, set())) >= MAX_CONNECTIONS_PER_USER:
                return False
            self._connections.add(ws)
            if user_id is not None:
                self._user_connections.setdefault(user_id, set()).add(ws)
            return True

    async def unregister(self, ws: WebSocket) -> None:
        async with self._lock:
            self._connections.discard(ws)
            for uid in list(self._user_connections):
                self._user_connections[uid].discard(ws)
                if not self._user_connections[uid]:
                    del self._user_connections[uid]

    @property
    def connection_count(self) -> int:
        return len(self._connections)

    def user_connection_count(self, user_id: int) -> int:
        return len(self._user_connections.get(user_id, set()))

    async def broadcast(self, message: dict[str, Any]) -> None:
        for ws in list(self._connections):
            try:
                await ws.send_json(message)
            except Exception:
                await self.unregister(ws)

    async def send_to_user(self, user_id: int, message: dict[str, Any]) -> int:
        sent = 0
        for ws in list(self._user_connections.get(user_id, set())):
            try:
                await ws.send_json(message)
                sent += 1
            except Exception:
                await self.unregister(ws)
        return sent


news_hub = NewsHub()
