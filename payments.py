import hashlib
import hmac
import json
import os
import time
from fastapi import APIRouter, Header, HTTPException, Request
from db import connect

router = APIRouter(prefix="/api/payments", tags=["payments"])

def signature_is_good(header, raw_body):
    try:
        parts = dict(p.split("=", 1) for p in header.split(","))
        sent_time = int(parts["t"])
        sent_sig = parts["v1"]
    except (ValueError, KeyError):
        return False
    if abs(time.time() - sent_time) > 300:  # older than 5 minutes: reject
        return False
    secret = os.environ["WEBHOOK_SECRET"].encode()
    expected = hmac.new(secret, f"{sent_time}.".encode() + raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, sent_sig)

@router.post("/webhook")
async def webhook(request: Request, x_signature: str = Header(default="")):
    raw = await request.body()
    if not signature_is_good(x_signature, raw):
        raise HTTPException(401, "Invalid signature")
    try:
        event = json.loads(raw)
        event_id = str(event["id"])
        order_id = int(event["data"]["order_id"])
        amount = int(event["data"]["amount"])
        event_type = event["type"]
    except (ValueError, KeyError, TypeError):
        raise HTTPException(422, "Bad webhook body")
    if event_type != "payment.succeeded":
        return {"status": "ignored"}

    with connect() as conn:
        is_new = conn.execute(
            "INSERT INTO webhook_events (id) VALUES (%s) ON CONFLICT DO NOTHING RETURNING id",
            (event_id,)).fetchone()
        if not is_new:
            return {"status": "duplicate"}
        row = conn.execute("SELECT total, status, paid FROM orders WHERE id=%s FOR UPDATE",
                           (order_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Order not found")
        total, status, paid = row
        if amount != total:
            raise HTTPException(422, "Amount does not match order total")
        if not paid:
            new_status = "ACCEPTED" if status == "PLACED" else status
            conn.execute("UPDATE orders SET paid=TRUE, status=%s WHERE id=%s", (new_status, order_id))
            conn.execute("INSERT INTO order_events (order_id, message) VALUES (%s,%s)",
                         (order_id, "Payment received, order accepted"))
    return {"status": "processed"}