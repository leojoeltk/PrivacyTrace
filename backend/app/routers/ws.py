from uuid import UUID

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.core.security import decode_jwt_token
from app.services.ws_manager import ws_manager

router = APIRouter(tags=["WebSockets"])


@router.websocket("/ws/alerts")
async def alerts_websocket(websocket: WebSocket, token: str = Query(...)):
    """Authenticated WebSocket channel for real-time privacy alert delivery."""
    payload = decode_jwt_token(token, "access")
    if not payload:
        await websocket.close(code=4401)
        return

    try:
        user_id = UUID(str(payload["sub"]))
    except ValueError:
        await websocket.close(code=4401)
        return

    await ws_manager.connect(user_id, websocket)
    try:
        await websocket.send_json({"type": "connected", "message": "PRIVACYTRACE alert stream active."})
        while True:
            # Keep connection alive; ignore client payloads
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_manager.disconnect(user_id, websocket)
    except Exception:
        await ws_manager.disconnect(user_id, websocket)
