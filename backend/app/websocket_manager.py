from typing import Dict, List
from fastapi import WebSocket


class MatchWebSocketManager:
    def __init__(self):
        self.active: Dict[int, List[WebSocket]] = {}

    async def connect(self, match_id: int, websocket: WebSocket):
        await websocket.accept()
        self.active.setdefault(match_id, []).append(websocket)

    def disconnect(self, match_id: int, websocket: WebSocket):
        conns = self.active.get(match_id, [])
        if websocket in conns:
            conns.remove(websocket)
        if not conns and match_id in self.active:
            del self.active[match_id]

    async def broadcast(self, match_id: int, message: dict):
        conns = list(self.active.get(match_id, []))
        stale = []
        for ws in conns:
            try:
                await ws.send_json(message)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.disconnect(match_id, ws)


manager = MatchWebSocketManager()
