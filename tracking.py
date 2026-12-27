import asyncio
import json
import math
import os
import jwt
from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from db import connect
from orders import COLUMNS, to_json, is_involved

router = APIRouter(prefix="/api/orders", tags=["tracking"])
SPEED_KMH = 20

def km_between(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(a))

def who_is_calling(request, token):
    header = request.headers.get("authorization", "")
    raw = header[7:] if header.lower().startswith("bearer ") else token
    if not raw:
        raise HTTPException(401, "Login required")
    try:
        return jwt.decode(raw, os.environ["JWT_SECRET"], algorithms=["HS256"])
    except jwt.InvalidTokenError:
        raise HTTPException(401, "Invalid or expired token")

def snapshot(order_id):
    with connect() as conn:
        row = conn.execute(f"SELECT {COLUMNS} FROM orders WHERE id=%s", (order_id,)).fetchone()
        if not row:
            return None
        order = to_json(row)
        place = lambda uid: conn.execute("SELECT lat, lng FROM users WHERE id=%s", (uid,)).fetchone()
        restaurant, customer = place(order["restaurant_id"]), place(order["customer_id"])
        rider = None
        if order["rider_id"]:
            rider = conn.execute("SELECT lat, lng FROM rider_locations WHERE rider_id=%s",
                                 (order["rider_id"],)).fetchone()
    eta = None
    if rider and restaurant[0] is not None and customer[0] is not None:
        if order["status"] == "PICKED_UP":
            km = km_between(*rider, *customer)
        elif order["status"] == "READY":
            km = km_between(*rider, *restaurant) + km_between(*restaurant, *customer)
        else:
            km = None
        if km is not None:
            eta = round(km / SPEED_KMH * 60, 1)
    return {"order_id": order["id"], "status": order["status"], "rider_id": order["rider_id"],
            "rider_location": {"lat": rider[0], "lng": rider[1]} if rider else None,
            "eta_minutes": eta}

def load_for_user(order_id, user):
    data = snapshot(order_id)
    if not data:
        raise HTTPException(404, "Order not found")
    with connect() as conn:
        row = conn.execute(f"SELECT {COLUMNS} FROM orders WHERE id=%s", (order_id,)).fetchone()
    if not is_involved(user, to_json(row)):
        raise HTTPException(403, "Not your order")

async def stream(request, order_id):
    last, beat = None, 0
    while True:
        if await request.is_disconnected():
            break
        data = await asyncio.to_thread(snapshot, order_id)
        text = json.dumps(data)
        if text != last or beat >= 10:
            yield f"event: update\ndata: {text}\n\n"
            last, beat = text, 0
        if data["status"] in ("DELIVERED", "CANCELLED"):
            break
        await asyncio.sleep(1)
        beat += 1

@router.get("/{order_id}/track")
async def track(order_id: int, request: Request, token: str = Query(default="")):
    user = who_is_calling(request, token)
    await asyncio.to_thread(load_for_user, order_id, user)
    return StreamingResponse(stream(request, order_id), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

@router.get("/{order_id}/story")
def story(order_id: int, request: Request, token: str = Query(default="")):
    user = who_is_calling(request, token)
    load_for_user(order_id, user)
    with connect() as conn:
        rows = conn.execute("SELECT created_at, message FROM order_events "
                            "WHERE order_id=%s ORDER BY id", (order_id,)).fetchall()
    return {"order_id": order_id,
            "story": [{"time": r[0].isoformat(), "what_happened": r[1]} for r in rows]}