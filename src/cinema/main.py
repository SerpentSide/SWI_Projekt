"""Cinema seat reservation API -- the HTTP layer (plain SQL, no ORM).

Routes, request validation and the mapping of domain errors to status codes. Reservation lifecycle
rules live in `reservations.py` (ADR-008), "occupied" in `availability.py`, notifications in
`notifications.py`, the connection and transaction in `db.py`. The movie/screening/login reads and
the movie insert below are catalogue data, not part of the reservation lifecycle.

Run:  uvicorn cinema.main:app --app-dir src --reload
Docs: http://localhost:8000/docs
"""

from __future__ import annotations

import json
import sqlite3
import traceback
from contextlib import asynccontextmanager
from datetime import date as Date, datetime, time, timedelta
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

import cinema.db
from cinema import applog, availability, notifications, reservations
from cinema.db import DB_PATH, add_pending_until, add_roles, connect, now, reset_db, top_up_screenings, write_tx  # noqa: F401  (DB_PATH, reset_db: `python -m cinema.main`)
from cinema.roles import Role
from cinema.seed import TZ, iso

log = applog.setup()  # C10: what is (not) logged and why -> cinema/applog.py


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Create and seed the database on first start; later, add what an older database lacks: the role
    column and staff accounts, the approval deadline column (CR-C08), and screenings when the schedule runs out."""
    conn = connect()
    try:
        exists = conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'movies'").fetchone()
    finally:
        conn.close()
    if exists is None:
        reset_db()
        log.info("startup db=%s action=created", cinema.db.DB_PATH)
    else:
        log.info("startup db=%s action=opened roles_added=%s pending_until_added=%s screenings_added=%d",
                 cinema.db.DB_PATH, add_roles(), add_pending_until(), top_up_screenings())
    yield
    log.info("shutdown db=%s", cinema.db.DB_PATH)


app = FastAPI(title="Cinema Seat Reservation", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(reservations.ReservationError)
def reservation_error(_request: Request, exc: reservations.ReservationError):
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.exception_handler(sqlite3.Error)
def store_error(request: Request, exc: sqlite3.Error):
    """The database could not be used. `write_tx` rolls back what it can, but the client cannot tell whether a
    write committed, so it must check the reservation state before repeating one (never a blind retry)."""
    route = request.scope.get("route")
    frame = traceback.extract_tb(exc.__traceback__)[-1]
    log.error(
        "store_error op=%s %s error=%s: %s at=%s:%d outcome=500",
        request.method, getattr(route, "path", request.url.path), type(exc).__name__, exc,
        frame.filename.rsplit("/", 1)[-1], frame.lineno,
    )
    return JSONResponse({"detail": "Reservation store unavailable; check the reservation state before retrying"},
                        status_code=500)


def get_db():
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


SCREENING_SQL = """
    SELECT s.id, s.movie_id, m.title AS movie_title, s.hall_id, h.name AS hall_name,
           s.starts_at, s.ends_at
    FROM screenings s JOIN movies m ON m.id = s.movie_id JOIN halls h ON h.id = s.hall_id
"""


def caller(x_user_id: int | None = Header(default=None), db=Depends(get_db)) -> dict | None:
    """Who is calling: the `X-User-Id` header (the `user_id` from /auth/login), or None when it is absent.

    No token yet - like the login itself, the header is trusted as sent."""
    if x_user_id is None:
        return None
    user = db.execute("SELECT id, email, role FROM users WHERE id = ?", (x_user_id,)).fetchone()
    if user is None:
        raise HTTPException(401, "Unknown user in X-User-Id")
    return user


def logged_in(user=Depends(caller)) -> dict:
    if user is None:
        raise HTTPException(401, "Log in first: send the X-User-Id header")
    return user


def role_of(user: dict | None) -> Role | None:
    return None if user is None else Role(user["role"])


def get_screening_or_404(db, screening_id: int) -> dict:
    screening = db.execute(SCREENING_SQL + " WHERE s.id = ?", (screening_id,)).fetchone()
    if screening is None:
        raise HTTPException(404, "Screening not found")
    return screening


# --- schemas ----------------------------------------------------------------


class LoginIn(BaseModel):
    email: str


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]


class MovieIn(BaseModel):
    title: str = Field(min_length=1)
    duration_minutes: int = Field(gt=0)
    year: int | None = None
    genres: list[str] = []
    description: str = ""
    poster_url: str | None = None
    csfd_url: str | None = None


class ReservationIn(BaseModel):
    user_id: int
    screening_id: int
    seat_ids: list[int] = Field(min_length=1)


# --- endpoints --------------------------------------------------------------


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/auth/login")
def login(body: LoginIn, db=Depends(get_db)):
    """No passwords yet: an email identifies the user, created on first login."""
    email = body.email.strip().lower()
    with write_tx(db):
        # OR IGNORE, not ON CONFLICT ... DO NOTHING: that upsert syntax needs SQLite >= 3.24
        db.execute("INSERT OR IGNORE INTO users (email) VALUES (?)", (email,))
    user = db.execute("SELECT id, email, role FROM users WHERE email = ?", (email,)).fetchone()
    return {"user_id": user["id"], "email": user["email"], "role": user["role"]}


@app.get("/movies")
def list_movies(db=Depends(get_db)):
    movies = db.execute(
        """SELECT id, title, duration_minutes, year, genres, description, poster_url, csfd_url
           FROM movies ORDER BY id"""
    ).fetchall()
    for movie in movies:
        movie["genres"] = json.loads(movie["genres"])
    return movies


@app.post("/movies", status_code=201)
def add_movie(body: MovieIn, user=Depends(logged_in), db=Depends(get_db)):
    """Add a movie to the programme (cinema manager only); every user is notified about it."""
    if role_of(user) != Role.ADMIN:
        raise HTTPException(403, "Only the cinema manager may add a movie")
    with write_tx(db):
        movie_id = db.execute(
            """INSERT INTO movies (title, duration_minutes, year, genres, description, poster_url, csfd_url)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (body.title, body.duration_minutes, body.year, json.dumps(body.genres, ensure_ascii=False),
             body.description, body.poster_url, body.csfd_url),
        ).lastrowid
    notifications.notify("new_movie", movie_id)
    return {"id": movie_id, **body.model_dump()}


@app.get("/screenings")
def list_screenings(movie_id: int | None = None, date: Date | None = None, db=Depends(get_db)):
    """Optional filters: ?movie_id=1&date=2026-09-28 (a local, Prague calendar day)."""
    sql, params = SCREENING_SQL + " WHERE 1 = 1", []
    if movie_id is not None:
        sql += " AND s.movie_id = ?"
        params.append(movie_id)
    if date is not None:
        start = datetime.combine(date, time(), TZ)
        sql += " AND s.starts_at >= ? AND s.starts_at < ?"
        params += [iso(start), iso(start + timedelta(days=1))]
    return db.execute(sql + " ORDER BY s.starts_at", params).fetchall()


@app.get("/screenings/{screening_id}")
def get_screening(screening_id: int, db=Depends(get_db)):
    return get_screening_or_404(db, screening_id)


@app.get("/screenings/{screening_id}/availability")
def screening_availability(screening_id: int, db=Depends(get_db)):
    screening = get_screening_or_404(db, screening_id)
    occupied = availability.occupied_seat_ids(db, screening_id, now())
    seats = db.execute(
        "SELECT id, row_label, seat_number FROM seats WHERE hall_id = ? ORDER BY row_label, seat_number",
        (screening["hall_id"],),
    ).fetchall()
    return {
        "screening_id": screening_id,
        "seats": [{**seat, "occupied": seat["id"] in occupied} for seat in seats],
    }


@app.post("/reservations", status_code=201)
def create_reservation(body: ReservationIn, db=Depends(get_db)):
    return reservations.create(db, body.user_id, body.screening_id, body.seat_ids, now())


@app.get("/reservations/{reservation_id}")
def get_reservation(reservation_id: int, db=Depends(get_db)):
    return reservations.get(db, reservation_id, now())


@app.get("/users/{user_id}/reservations")
def list_user_reservations(user_id: int, db=Depends(get_db)):
    return reservations.list_for_user(db, user_id, now())


@app.post("/reservations/{reservation_id}/confirm")
def confirm_reservation(reservation_id: int, user=Depends(caller), db=Depends(get_db)):
    state = reservations.confirm(db, reservation_id, now(), role_of(user))
    # OP-03 step 5, after the commit; Reservation Management does not know about notifications.
    notifications.notify("reservation_confirmed" if state == "CONFIRMED" else "reservation_pending_approval",
                         reservation_id)
    return {"reservation_id": reservation_id, "state": state}


@app.post("/reservations/{reservation_id}/cancel")
def cancel_reservation(reservation_id: int, user=Depends(caller), db=Depends(get_db)):
    at = now()  # one instant: the transition writes it as cancelled_at (OP-04)
    state = reservations.cancel(db, reservation_id, at, role_of(user))
    return {"reservation_id": reservation_id, "state": state, "cancelled_at": at}


@app.post("/reservations/{reservation_id}/decision")
def decide_reservation(reservation_id: int, body: DecisionIn, user=Depends(logged_in), db=Depends(get_db)):
    """v0.2 OP-05: a box office operator approves or rejects a PENDING_APPROVAL reservation (anyone else: 403)."""
    state = reservations.decide(db, reservation_id, body.decision, now(), role_of(user))
    log.info("decision reservation=%d decision=%s by=%s outcome=%s", reservation_id, body.decision, user["role"], state)
    notifications.notify("reservation_approved" if state == "CONFIRMED" else "reservation_rejected", reservation_id)
    return {"reservation_id": reservation_id, "state": state}


@app.post("/users/{user_id}/notifications/deliver")
def deliver_notifications(user_id: int, db=Depends(get_db)):
    """The browser's poll. POST because it changes state (marks the messages delivered)."""
    return notifications.deliver(db, user_id)


if __name__ == "__main__":  # PYTHONPATH=src python -m cinema.main  -> wipe DB, reseed
    reset_db()
    print(f"Database {DB_PATH} reset and seeded.")
