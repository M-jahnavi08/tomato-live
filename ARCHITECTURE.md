# Architecture

```
Customer/Restaurant/Rider --> FastAPI --> PostgreSQL
                                 |            ^
                      dispatch worker --------+
                    (background thread, every 1 second)
```

## Data model
- users: role, capacity, active_orders (database refuses to exceed capacity)
- orders: status, total, paid, rider_id; unique (customer_id, idempotency_key)
- offers: unique index allows only one pending offer per order
- rider_locations: latest position per rider
- webhook_events: processed event ids (replay protection)
- order_events: the "story" of each order

## No double assignment
Accepting is one transaction: (1) offer must be pending and unexpired,
(2) rider must have space, (3) order must still have no rider. If any check
fails, everything rolls back and the rider gets 409. A late accept hits (1).

## Location writes
One upsert per ping, one row per rider. Offline = updated_at older than 60s.

## Trade-offs
- Postgres instead of Redis: fewer moving parts. Redis GEO would scale better.
- Distance uses haversine in SQL, not PostGIS.
- Dispatch worker runs inside the web process. Free hosting sleeps when idle.
- AI support is rule-based, not an LLM.