import os
from fastapi import Depends, FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException
from auth import make_token, require
from db import connect
from orders import router as orders_router
from payments import router as payments_router
from contextlib import asynccontextmanager
import dispatch
from riders import router as riders_router
from tracking import router as tracking_router
from support import router as support_router

@asynccontextmanager
async def lifespan(app):
    dispatch.start()
    yield

app = FastAPI(title="Tomato Live", lifespan=lifespan)

app.include_router(orders_router)
app.include_router(payments_router)
app.include_router(riders_router)
app.include_router(tracking_router)
app.include_router(support_router)

def error(status, message):
    return JSONResponse({"error": {"code": status, "message": message}}, status_code=status)

@app.exception_handler(HTTPException)
def http_error(request, exc):
    return error(exc.status_code, exc.detail)

@app.exception_handler(RequestValidationError)
def input_error(request, exc):
    return error(422, "Invalid input")

class Point(BaseModel):
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)

class Actors(BaseModel):
    riders: int = Field(ge=0, le=200)
    restaurants: int = Field(ge=0, le=200)
    customers: int = Field(ge=0, le=500)
    near: Point
    rider_capacity: int = Field(2, ge=1, le=10)

@app.get("/", include_in_schema=False)
def home():
    return RedirectResponse("/docs")

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/api/eval/actors")
def create_actors(body: Actors):
    if os.getenv("EVAL_MODE") != "true":
        raise HTTPException(404, "Not found")
    result = {}
    with connect() as conn:
        for role in ["rider", "restaurant", "customer"]:
            people = []
            for _ in range(getattr(body, role + "s")):
                user_id = conn.execute(
                    "INSERT INTO users (role, capacity, lat, lng) VALUES (%s, %s, %s, %s) RETURNING id",
                    (role, body.rider_capacity, body.near.lat, body.near.lng)).fetchone()[0]
                person = {"id": user_id, "token": make_token(user_id, role)}
                if role == "rider":
                    person["capacity"] = body.rider_capacity
                people.append(person)
            result[role + "s"] = people
    return result
@app.get("/api/me")
def me(user=Depends(require("customer", "restaurant", "rider", "admin"))):
    return user