from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from auth import require
from db import connect

router = APIRouter(prefix="/api/riders", tags=["riders"])

class Ping(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)

def own_rider(user, rider_id):
    if user["role"] != "admin" and int(user["sub"]) != rider_id:
        raise HTTPException(403, "Not your rider account")

@router.post("/{rider_id}/location")
def send_location(rider_id: int, body: Ping, user=Depends(require("rider"))):
    own_rider(user, rider_id)
    with connect() as conn:
        conn.execute(
            "INSERT INTO rider_locations (rider_id, lat, lng) VALUES (%s,%s,%s) "
            "ON CONFLICT (rider_id) DO UPDATE "
            "SET lat = EXCLUDED.lat, lng = EXCLUDED.lng, updated_at = now()",
            (rider_id, body.lat, body.lng))
    return {"status": "ok"}

@router.get("/{rider_id}/offers")
def list_offers(rider_id: int, user=Depends(require("rider", "admin"))):
    own_rider(user, rider_id)
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, order_id FROM offers "
            "WHERE rider_id=%s AND status='pending' AND expires_at > now() ORDER BY id",
            (rider_id,)).fetchall()
    return {"offers": [{"offer_id": r[0], "order_id": r[1]} for r in rows]}

@router.post("/{rider_id}/offers/{offer_id}/accept")
def accept_offer(rider_id: int, offer_id: int, user=Depends(require("rider"))):
    own_rider(user, rider_id)
    with connect() as conn:
        offer = conn.execute(
            "UPDATE offers SET status='accepted' "
            "WHERE id=%s AND rider_id=%s AND status='pending' AND expires_at > now() "
            "RETURNING order_id", (offer_id, rider_id)).fetchone()
        if not offer:
            raise HTTPException(409, "Offer expired or no longer available")
        order_id = offer[0]
        has_space = conn.execute(
            "UPDATE users SET active_orders = active_orders + 1 "
            "WHERE id=%s AND active_orders < capacity RETURNING id", (rider_id,)).fetchone()
        if not has_space:
            raise HTTPException(409, "Rider is already carrying the maximum number of orders")
        taken = conn.execute(
            "UPDATE orders SET rider_id=%s WHERE id=%s AND rider_id IS NULL AND status='READY' "
            "RETURNING id", (rider_id, order_id)).fetchone()
        if not taken:
            raise HTTPException(409, "Order was already taken")
        conn.execute("INSERT INTO order_events (order_id, message) VALUES (%s,%s)",
                     (order_id, f"Rider {rider_id} accepted the order"))
    return {"status": "accepted", "order_id": order_id}