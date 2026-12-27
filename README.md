# Tomato Live: order dispatch and live tracking backend

Live: https://tomato-live-bkxh.onrender.com/docs
(Free hosting sleeps when idle. The first request can take about 60 seconds.)

## Stack
FastAPI (Python), PostgreSQL (Neon), deployed on Render.

## Run locally
1. `python -m venv venv`
2. `venv\Scripts\python -m pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill it in
4. `venv\Scripts\python db.py`
5. `venv\Scripts\python -m uvicorn main:app --reload`

## Test logins
POST /api/eval/actors (needs EVAL_MODE=true) returns ids and tokens
for riders, restaurants and customers.

## Features
| Item | Status |
|---|---|
| M1 Auth (JWT, roles, validation, one error format) | Done |
| M2 Order state machine, idempotent orders | Done |
| M3 Rider locations, offline after 60s | Done (Postgres, latest position per rider) |
| M4 Dispatch, 30s offers, no double assignment | Done |
| M5 Live tracking and ETA (SSE) | Done: GET /api/orders/:id/track |
| M6 Payment webhook (signature, replay, idempotent) | Done |
| M7 AI support | Done: rule-based tools, no LLM, never invents status |
| Order story (extra) | GET /api/orders/:id/story |
| Tests | State machine unit tests only |
| Bonus | Not done |

## Tracking
SSE: GET /api/orders/:id/track with header `Authorization: Bearer <token>`
(or `?token=` for browsers). Sends `event: update` with status,
rider_location, eta_minutes.

## AI usage log
Used Claude to plan the architecture and draft code. I ran, tested and
reviewed each part and can explain it.