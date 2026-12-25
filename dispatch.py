import threading
import time
from db import connect

RADIUS_KM = 5
OFFER_SECONDS = 30

NEAREST_RIDER = """
SELECT u.id,
  6371 * 2 * asin(sqrt(
    power(sin(radians(l.lat - %(lat)s) / 2), 2) +
    cos(radians(%(lat)s)) * cos(radians(l.lat)) *
    power(sin(radians(l.lng - %(lng)s) / 2), 2))) AS km
FROM users u
JOIN rider_locations l ON l.rider_id = u.id
WHERE u.role = 'rider'
  AND l.updated_at > now() - interval '60 seconds'
  AND u.active_orders + (SELECT count(*) FROM offers p
                         WHERE p.rider_id = u.id AND p.status = 'pending') < u.capacity
  AND NOT EXISTS (SELECT 1 FROM offers t
                  WHERE t.rider_id = u.id AND t.order_id = %(order)s)
ORDER BY km
LIMIT 1
"""

def expire_offers(conn):
    rows = conn.execute(
        "UPDATE offers SET status='expired' WHERE status='pending' AND expires_at < now() "
        "RETURNING order_id, rider_id").fetchall()
    for order_id, rider_id in rows:
        conn.execute("INSERT INTO order_events (order_id, message) VALUES (%s,%s)",
                     (order_id, f"Rider {rider_id} did not reply in {OFFER_SECONDS} seconds, trying the next rider"))

def offer_ready_orders(conn):
    orders = conn.execute("""
        SELECT o.id, r.lat, r.lng
        FROM orders o JOIN users r ON r.id = o.restaurant_id
        WHERE o.status = 'READY' AND o.rider_id IS NULL
          AND NOT EXISTS (SELECT 1 FROM offers f WHERE f.order_id = o.id AND f.status = 'pending')
        ORDER BY o.id LIMIT 50
        FOR UPDATE OF o SKIP LOCKED""").fetchall()
    for order_id, lat, lng in orders:
        if lat is None:
            continue
        rider = conn.execute(NEAREST_RIDER, {"lat": lat, "lng": lng, "order": order_id}).fetchone()
        if not rider or rider[1] > RADIUS_KM:
            continue
        rider_id, km = rider
        conn.execute(
            "INSERT INTO offers (order_id, rider_id, expires_at) "
            "VALUES (%s, %s, now() + make_interval(secs => %s))",
            (order_id, rider_id, OFFER_SECONDS))
        conn.execute("INSERT INTO order_events (order_id, message) VALUES (%s,%s)",
                     (order_id, f"Asked rider {rider_id} ({km * 1000:.0f} m from the restaurant)"))

def run_forever():
    while True:
        try:
            with connect() as conn:
                expire_offers(conn)
                offer_ready_orders(conn)
        except Exception as problem:
            print("dispatch error:", problem)
        time.sleep(1)

def start():
    threading.Thread(target=run_forever, daemon=True).start()