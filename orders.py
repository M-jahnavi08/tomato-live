from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from auth import require
from db import connect
from state import check

router = APIRouter(prefix="/api/orders", tags=["orders"])

COLUMNS = "id, status, total, customer_id, restaurant_id, rider_id, paid"

class NewOrder(BaseModel):
    restaurant_id: int
    total: int = Field(gt=0)

class StatusChange(BaseModel):
    status: str

def to_json(row):
    return {"id": row[0], "status": row[1], "total": row[2], "customer_id": row[3],
            "restaurant_id": row[4], "rider_id": row[5], "paid": row[6]}

def is_involved(user, order):
    uid, role = int(user["sub"]), user["role"]
    return (role == "admin" or (role == "customer" and order["customer_id"] == uid)
            or (role == "restaurant" and order["restaurant_id"] == uid)
            or (role == "rider" and order["rider_id"] == uid))

@router.post("", status_code=201)
def create_order(body: NewOrder, idempotency_key: str = Header(min_length=1),
                 user=Depends(require("customer"))):
    customer_id = int(user["sub"])
    with connect() as conn:
        found = conn.execute("SELECT 1 FROM users WHERE id=%s AND role='restaurant'",
                             (body.restaurant_id,)).fetchone()
        if not found:
            raise HTTPException(404, "Restaurant not found")
        new = conn.execute(
            "INSERT INTO orders (customer_id, restaurant_id, total, idempotency_key) "
            "VALUES (%s,%s,%s,%s) ON CONFLICT (customer_id, idempotency_key) DO NOTHING "
            "RETURNING id", (customer_id, body.restaurant_id, body.total, idempotency_key)).fetchone()
        if new:
            conn.execute("INSERT INTO order_events (order_id, message) VALUES (%s,%s)",
                         (new[0], "Order placed, waiting for payment"))
        row = conn.execute(
            f"SELECT {COLUMNS} FROM orders WHERE customer_id=%s AND idempotency_key=%s",
            (customer_id, idempotency_key)).fetchone()
    return to_json(row)

@router.get("/{order_id}")
def get_order(order_id: int, user=Depends(require("customer", "restaurant", "rider", "admin"))):
    with connect() as conn:
        row = conn.execute(f"SELECT {COLUMNS} FROM orders WHERE id=%s", (order_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Order not found")
    order = to_json(row)
    if not is_involved(user, order):
        raise HTTPException(403, "Not your order")
    return order

@router.post("/{order_id}/status")
def change_status(order_id: int, body: StatusChange,
                  user=Depends(require("customer", "restaurant", "rider", "admin"))):
    with connect() as conn:
        row = conn.execute(f"SELECT {COLUMNS} FROM orders WHERE id=%s FOR UPDATE",
                           (order_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Order not found")
        order = to_json(row)
        if not is_involved(user, order):
            raise HTTPException(403, "Not your order")
        if order["status"] == body.status:
            return order
        try:
            check(order["status"], body.status, user["role"], order["paid"])
        except ValueError as problem:
            codes = {"ILLEGAL_TRANSITION": 409, "FORBIDDEN": 403, "PAYMENT_REQUIRED": 402}
            raise HTTPException(codes[str(problem)], str(problem))
        conn.execute("UPDATE orders SET status=%s WHERE id=%s", (body.status, order_id))
        if body.status == "DELIVERED" and order["rider_id"]:
            conn.execute("UPDATE users SET active_orders = active_orders - 1 WHERE id=%s",
                         (order["rider_id"],))
        conn.execute("INSERT INTO order_events (order_id, message) VALUES (%s,%s)",
                     (order_id, f"Status changed from {order['status']} to {body.status}"))
        order["status"] = body.status
    return order