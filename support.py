from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from auth import require
from db import connect
from tracking import snapshot

router = APIRouter(prefix="/api/support", tags=["support"])

class Question(BaseModel):
    question: str
    order_id: int | None = None

REASONS = {
    "awaiting_payment": "Payment has not been confirmed yet.",
    "restaurant_preparing": "The restaurant is still preparing the order.",
    "waiting_for_rider_reply": "We asked a rider and are waiting for their reply.",
    "rider_did_not_respond": "A rider did not reply in time, so we asked the next rider.",
    "no_rider_available": "No rider is available nearby right now.",
    "rider_heading_to_restaurant": "A rider has accepted and is heading to the restaurant.",
    "in_transit": "The rider has picked up the food and is on the way.",
    "delivered": "The order was delivered.",
    "cancelled": "The order was cancelled.",
}

def tool_get_order_status(order_id):
    with connect() as conn:
        row = conn.execute("SELECT status, paid, customer_id, rider_id FROM orders WHERE id=%s",
                           (order_id,)).fetchone()
    return row

def tool_get_order_story(order_id):
    with connect() as conn:
        rows = conn.execute("SELECT message FROM order_events WHERE order_id=%s ORDER BY id",
                            (order_id,)).fetchall()
    return [r[0] for r in rows]

def classify(status, paid, rider_id, events):
    text = " ".join(events)
    if status == "DELIVERED": return "delivered"
    if status == "CANCELLED": return "cancelled"
    if not paid: return "awaiting_payment"
    if status in ("PLACED", "ACCEPTED"): return "restaurant_preparing"
    if status == "PICKED_UP": return "in_transit"
    if rider_id: return "rider_heading_to_restaurant"
    if "did not reply" in text: return "rider_did_not_respond"
    if "Asked rider" in text: return "waiting_for_rider_reply"
    return "no_rider_available"

@router.post("/ask")
def ask(body: Question, user=Depends(require("customer", "admin"))):
    order_id = body.order_id
    if order_id is None:
        with connect() as conn:
            row = conn.execute("SELECT id FROM orders WHERE customer_id=%s ORDER BY id DESC LIMIT 1",
                               (int(user["sub"]),)).fetchone()
        if not row:
            raise HTTPException(404, "No orders found")
        order_id = row[0]
    found = tool_get_order_status(order_id)
    if not found:
        raise HTTPException(404, "Order not found")
    status, paid, customer_id, rider_id = found
    if user["role"] != "admin" and customer_id != int(user["sub"]):
        raise HTTPException(403, "Not your order")
    events = tool_get_order_story(order_id)
    reason = classify(status, paid, rider_id, events)
    live = snapshot(order_id)
    eta = live["eta_minutes"] if live else None
    answer = f"Your order {order_id} is {status}. {REASONS[reason]}"
    if eta is not None:
        answer += f" Estimated arrival: about {eta} minutes."
    return {"answer": answer, "order_id": order_id, "status": status,
            "delay_reason": reason, "eta_minutes": eta,
            "tools_used": ["get_order_status", "get_order_story"]}