# Cinema Seat Reservation

A reservation system for cinema seats, built for SWI. The reserved resource is an
**individual seat** for a given screening; a reservation may hold several seats at once.

| | |
|---|---|
| **Members** | *Jan Procházka (PRO0387), Jiří Ševeček (SEV0181), Šimon Adámek (ADA0306), Stanislav Urban (URB0283)* |
| **Repository** | https://github.com/SerpentSide/SWI_Projekt |
| **Stack** | Python 3.11 · FastAPI · SQLite · pytest ([why](docs/architecture-and-decisions.md#adr-002--python-311--fastapi--sqlite)) |

## Documentation

| Document | Contains |
|---|---|
| [docs/intent-and-change.md](docs/intent-and-change.md) | Project Frame, selected future pressure, the C01 change + review loop, the **C08 Change Card CR-C08** (pending approval limit) |
| [docs/architecture-and-decisions.md](docs/architecture-and-decisions.md) | Architecture sketch, ADR-001 … ADR-009, C03 Part A (AS-IS trace of Confirm Reservation) and the C05 Detailed Design of the Reservation lifecycle |
| [docs/evidence-and-evolution.md](docs/evidence-and-evolution.md) | C01 engineering spike, C02 evidence (specification → running app), C03 architecture evidence, why there is no C04 artifact, C05 DD verification evidence, the v0.3 change after C05, the C08 before baseline + TC-C08-01/02, the **C09 Integration, CI and Release Record**, the **C10 operations and logs record**, the **C11 validation plan** (Czech); raw logs in `docs/evidence/c09/`, `docs/evidence/c10/`, C11 scripts in `docs/evidence/c11/` |
| [docs/evidence/c12/C12_P1.md](docs/evidence/c12/C12_P1.md) | C12: validation record (Czech), method A + B questions, problems P1–P10.  |
| [SUBMISSION.md](SUBMISSION.md) | Final submission: product status, declared functionality, index of C01–C12 deliverables, release decision |
| [docs/operations-specification.md](docs/operations-specification.md) | C02: full spec of the four core operations (Create, Check Availability, Confirm, Cancel), the v0.2 Approve operation, and the shared business rules/invariants (BR-01 .. BR-04); baseline v0.4 |
| [docs/c02-review.md](docs/c02-review.md) | C02: the acceptance-gate check for each operation, extracted from the spec so it can be reviewed on its own |
| [docs/diagrams.md](docs/diagrams.md) | C02: use-case, lifecycle (state) and per-operation activity diagrams, with a table tracing each transition to spec text and a test |
| [docs/c02-change-impact.md](docs/c02-change-impact.md) | C02: impact analysis of the approval change (v0.1 → v0.2), done before the specification was edited |
| [docs/c03-architecture.md](docs/c03-architecture.md) | C03: drivers, responsibilities, decision question, alternatives, ADR-008 decision, context / static / runtime / sequence / class views, cross-view check, AS-IS → TO-BE delta |
| [docs/where-to-find-what.md](docs/where-to-find-what.md) | Navigation map: ADRs, drivers, operations, rules -> where they live in docs, code and tests |
| [docs/review.html](docs/review.html) | Team review page — every C01 decision with what it costs. Open it in a browser (double-click, no server needed). Written in Czech for the team. |

## Screenshots

**Program:** calendar with the days that have screenings, and the list of movies.

![Program: calendar and movie list](images/Screenshot%201.png)

**Seat map:** choosing seats for one screening (grey = free, red = taken, pink = selected).

![Seat map of a screening](images/Screenshot%202.png)

## Project status (final, `main`)

| | |
|---|---|
| **Specification** | baseline **v0.4** = v0.3 + CR-C08: a pending approval expires 30 minutes after confirm (team sign-off of v0.3 and v0.4 still unticked in [docs/diagrams.md](docs/diagrams.md)) |
| **Change** | [C08 Change Card CR-C08](docs/intent-and-change.md#c08--cr-c08-pending-approval-limit--controlled-change-card) — ACCEPT option A, [ADR-009](docs/architecture-and-decisions.md#adr-009--a-pending-approval-expires-lazily-at-a-stored-deadline-cr-c08) |
| **Tests** | **112 passed** on `main` (C08 before `3b8f4bf`: 97 · C09 after `5984d13`: 108 · C10 log tests: +4) |
| **Operations / validation** | C10 operational trials and application log done; C11 validation plan A–D written;  |
| **Release** | **CONDITIONAL** for a local demo of Create → Confirm → BR-02 — open: peer review, independent clean checkout by a second member, green CI re-run ([C09 record](docs/evidence-and-evolution.md#c09---integration-ci-and-release-record)), real C12 validation. Details: [SUBMISSION.md](SUBMISSION.md) |
| **Known gaps** | no real login (password not checked, `X-User-Id` trusted); no owner check on confirm/cancel; no e-mail; the UI has no "my reservations" list, reservation number, cancel or box-office screen; VIP row J not marked in the seat map; no notification when a pending request expires; `/health` says `ok` while the database is down; backend dependencies not pinned |

## The domain in one screen

**Resource:** `Seat` (hall, row, number) — occupied for the duration of the screening.
**Reservation:** one viewer's claim on 1..N seats of one screening.
**States:** `DRAFT` → `CONFIRMED` → `CANCELLED`, plus `EXPIRED` when a hold runs out. Seats that
need approval (v0.2) go `DRAFT` → `PENDING_APPROVAL` → `CONFIRMED` or `REJECTED`; a pending request
that nobody decides within **30 minutes** expires (v0.4, CR-C08); the full
lifecycle is in [docs/diagrams.md](docs/diagrams.md).

```
create   : [start] -> DRAFT
confirm  : DRAFT -> CONFIRMED                       (no seat needs approval; until the screening starts, v0.3)
           DRAFT -> PENDING_APPROVAL                (a seat needs approval; until the screening starts, v0.3)
approve  : PENDING_APPROVAL -> CONFIRMED           (until the screening starts and within 30 min of confirm, v0.4)
reject   : PENDING_APPROVAL -> REJECTED
cancel   : DRAFT | PENDING_APPROVAL | CONFIRMED -> CANCELLED   (until the screening starts)
derived  : DRAFT (hold passed) -> EXPIRED
           PENDING_APPROVAL (screening started, or 30 min after confirm -- v0.4) -> EXPIRED
```

**Occupied** = a seat with a `CONFIRMED` reservation, a `DRAFT` one whose 15-minute hold is
still running, *or* a `PENDING_APPROVAL` one while the screening has not started and its 30-minute
approval deadline (`pending_until`, v0.4) has not passed. Both business
rules stand on this one definition.

**Common rule.** Two confirmed reservations for the same seat must not overlap in time.
Enforced by the database — see [ADR-004](docs/architecture-and-decisions.md#adr-004--double-booking-is-prevented-by-a-database-constraint-not-application-code).

**Domain-specific rule — no orphan seat.** A reservation must not leave exactly one free
seat isolated between occupied seats in the same row. The ends of a row count as occupied.

```
Row A, 8 seats.  [X] occupied   [ ] free   [R] being reserved

  [X][X][ ][ ][ ][ ][X][X]   starting point
  [X][X][R][R][ ][ ][X][X]   OK
  [X][X][R][ ][R][ ][X][X]   REJECT -- A4 would be orphaned
  [X][X][ ][R][R][R][X][X]   REJECT -- A3 would be orphaned
```

**Roles.** Every user has one (`users.role`, `src/cinema/roles.py`); the caller says who they are
with the `X-User-Id` header (the `user_id` from `/auth/login`). No passwords yet, so the header is
trusted as sent.

| Role | Who | May |
|---|---|---|
| `VIEWER` | the customer; every new login | create, confirm, cancel reservations |
| `BOX_OFFICE` | the operator who sells tickets (`boxoffice@example.com`) | everything a viewer may, plus approve / reject (OP-05) |
| `ADMIN` | the cinema manager (`admin@example.com`) | everything the box office may, plus add movies |

Not yet: an owner check (a viewer can still confirm or cancel someone else's reservation).

**Boundary.** `NotificationService` (`src/cinema/notifications.py`) — an interface the
operations call after their transaction commits. Today's implementation delivers **browser
notifications**: messages go to a `notifications` table, and the frontend polls for them and
shows them with the browser's Notification API (bell icon in the header turns them on). A
third-party e-mail/SMS provider would be another implementation of the same interface.
A failed notification never fails a confirmed reservation.

| Event | Who is notified |
|---|---|
| confirm ends `CONFIRMED` | the viewer — "Rezervace potvrzena" |
| confirm ends `PENDING_APPROVAL` (VIP seat) | the viewer — "Rezervace uložena - čeká na schválení" |
| box office approves / rejects | the viewer — "Rezervace schválena" / "Rezervace zamítnuta" |
| a movie is added (`POST /movies`) | every user — "Nový film v programu" |

## CP1 walking skeleton

One end-to-end path, defined for CP1. **It runs today** — `tests/test_api.py::test_walking_skeleton`.

```
POST /reservations
  → validate          screening exists; seats belong to that screening's hall;
                      seats are not occupied; no-orphan rule holds
  → persist           INSERT reservation (state = DRAFT, hold_until = now + 15 min)
                      + one reservation_seats row per seat, in one BEGIN IMMEDIATE
                      transaction (concurrent creates are serialised by SQLite's write lock)
  → return            201 Created  { "reservation_id": 42, "state": "DRAFT", "hold_until": "..." }
  → automated check   pytest: POST returns 201 with an id
                             → GET /reservations/42 reports DRAFT
                             → GET /screenings/1/availability shows those seats occupied
```

Error responses on this path: `404` unknown screening or seat, `409` a seat is already
taken (also the loser of two simultaneous creates), `422` the no-orphan rule rejects
the selection. The `uq_confirmed_seat_per_screening` index (ADR-004) guards the later step,
confirm, where the `UniqueViolation` race lives.

## Running what exists today

The repository contains the schema, a simple FastAPI backend (`src/cinema/main.py`), a
React frontend (`src/frontend/`) and the C01 engineering spike.

On Windows, one command does everything (venv, dependencies, backend and frontend); Ctrl+C stops both:

```powershell
.\start.ps1
```

Or step by step:

```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
./.venv/bin/python -m pytest tests/ -v          # API tests + the spike, SQLite files in tmp_path
./.venv/bin/uvicorn cinema.main:app --app-dir src --reload   # API on http://localhost:8000/docs
npm --prefix src/frontend ci && npm --prefix src/frontend run dev   # UI on http://localhost:5173
```

Expected result: **112 passed** — `test_c02_operations.py` 58, `test_c09_pending_limit.py` 10, `test_api.py` 9,
`test_lifecycle.py` 11, `test_notifications.py` 7, `test_c05_transition.py` 7, `test_architecture.py` 4,
`test_c10_logging.py` 4, `test_double_booking_spike.py` 2. Among them:

```
tests/test_api.py::test_walking_skeleton PASSED
tests/test_api.py::test_taken_seat_is_409 PASSED
tests/test_api.py::test_orphan_seat_is_422 PASSED
tests/test_api.py::test_unknown_screening_or_seat_is_404 PASSED
tests/test_api.py::test_seed_has_no_hall_overlaps_or_orphans PASSED
tests/test_api.py::test_double_confirm_is_409 PASSED
tests/test_double_booking_spike.py::test_without_db_constraint_the_seat_is_sold_twice PASSED
tests/test_double_booking_spike.py::test_with_db_constraint_the_seat_is_sold_once     PASSED
```

The first spike test is meant to pass by *reproducing the double-booking bug* with the
safety index dropped; the second shows the index preventing it. No external service to
start or tear down — SQLite is a file, created fresh per test by pytest's `tmp_path` fixture.
The integration tests in `test_c09_pending_limit.py` go through the real API into that SQLite file
and read the committed state back through a second connection; only the server clock is controlled.

### One command: build and test (C09)

```bash
./scripts/check.sh                   # venv + dependencies, all backend tests, frontend npm ci + build
SKIP_FRONTEND=1 ./scripts/check.sh   # backend only, no Node.js needed
```

Exit code `0` means every step passed. Reports go to `build/` (`pytest-junit.xml`, `pytest.log`,
`pip-freeze.txt` with the resolved dependency versions). The same script runs in GitHub Actions on every
push and pull request (`.github/workflows/ci.yml`). It is a bash script: on Windows run it from Git Bash or
WSL, or use the step-by-step commands above.

### Clean checkout

Needs Python ≥ 3.11 (CI uses 3.13), git, and for the frontend Node.js ≥ 20 with npm. No environment
variables are required; `CINEMA_DB` optionally points the API at another SQLite file. No secrets exist.

```bash
git clone https://github.com/SerpentSide/SWI_Projekt.git swi-clean && cd swi-clean
git checkout main                     # or the commit/tag under test
./scripts/check.sh                    # expect: 112 passed, frontend built, "ALL CHECKS PASSED", exit 0
./.venv/bin/uvicorn cinema.main:app --app-dir src --port 8000 &
curl -s localhost:8000/health         # expect: {"status":"ok"}
```

The first start creates `cinema.sqlite3` with demo data. An existing database from an older version is
upgraded in place at startup (the `users.role` column and, since v0.4, `reservations.pending_until`); a
pending request stored before v0.4 has no deadline and reads `EXPIRED`.

The API keeps its data in `cinema.sqlite3` in the repository root (override with the
`CINEMA_DB` environment variable). On first start it creates the schema and loads demo
data: `seed.sql` plus random screenings and already-reserved seats from `seed.py`
(from today to the end of next month). On every later start, if the latest screening is less
than a week away, it adds new screenings from the day after it to the end of next month, so an
old database never runs out of bookable screenings; existing data is kept. To wipe
it and reseed: `PYTHONPATH=src ./.venv/bin/python -m cinema.main` (needed after a schema
change, e.g. the `notifications` table — the API only creates the schema in an empty file; the
exceptions are `users.role`, which it adds to an older database together with the staff accounts, and
`reservations.pending_until` (v0.4), which it adds as an empty column).

**Log (C10).** The API writes one-line events to stderr, next to uvicorn's own lines, UTC time first:
`startup` / `shutdown`, `store_error` (the database could not be used), `decision` (box office approve / reject)
and failed notifications. Successes and ordinary rejections (409/422/403) are not logged. Level:
`CINEMA_LOG_LEVEL` (default `INFO`). What and why: `src/cinema/applog.py`.

The frontend calls the API through Vite's dev proxy (`/api` → `localhost:8000`), so start
the backend first.

**Demo accounts** (from `seed.sql`). Passwords are not checked, so type anything. Any other
e-mail creates a new `VIEWER` on first login.

| E-mail | Role | Use it to |
|---|---|---|
| `demo@example.com` | `VIEWER` | reserve as a customer with a clean account (no seeded reservations) |
| `viewer1@example.com` … `viewer5@example.com` | `VIEWER` | customers who own the randomly seeded `CONFIRMED` reservations |
| `boxoffice@example.com` | `BOX_OFFICE` | approve or reject a VIP-row (`J`) reservation |
| `admin@example.com` | `ADMIN` | add a movie (`POST /movies`), and anything the box office does |

| Endpoint | |
|---|---|
| `POST /auth/login` `{email}` | returns `user_id` and `role` (user created on first login as `VIEWER`, no password yet) |
| `GET /movies` | all movies |
| `GET /screenings?movie_id=&date=` | screenings, optionally filtered |
| `GET /screenings/{id}` | one screening |
| `GET /screenings/{id}/availability` | every seat of the hall with `occupied` |
| `POST /reservations` `{user_id, screening_id, seat_ids}` | 201 DRAFT hold · 404 · 409 taken · 422 orphan seat |
| `GET /reservations/{id}` | reservation with its seats (and `pending_until`, the approval deadline, once pending) |
| `GET /users/{id}/reservations` | a user's reservations |
| `POST /reservations/{id}/confirm` | DRAFT → CONFIRMED, or DRAFT → PENDING_APPROVAL (deadline now + 30 min) if a seat needs approval (409 if expired, seat taken or the screening has started) |
| `POST /reservations/{id}/cancel` | → CANCELLED, returns `cancelled_at` (until the screening starts) |
| `POST /reservations/{id}/decision` `{decision: approve\|reject}` | `BOX_OFFICE` / `ADMIN`: PENDING_APPROVAL → CONFIRMED / REJECTED · 401 no `X-User-Id` · 403 other role · 409 after the 30-minute limit or the screening start |
| `POST /movies` `{title, duration_minutes, …}` | `ADMIN`: add a movie; notifies every user · 401 · 403 |
| `POST /users/{id}/notifications/deliver` | the browser's poll: undelivered notifications, marked delivered |
| `GET /health` | liveness check only (answers `ok` even when the database is down) |

## Repository layout

```
README.md                            this file -- domain summary + walking skeleton
SUBMISSION.md                        final submission: status, declared functionality, C01-C12 index, release decision
images/                              UI screenshots used in this README
requirements.txt                     runtime deps (FastAPI)
requirements-dev.txt                 test deps
pytest.ini                           pytest settings (src on the path)
start.ps1                            Windows: venv, dependencies, backend and frontend in one command
scripts/check.sh                     C09: one command for dependencies, all tests and the frontend build (also CI)
.github/workflows/ci.yml             C09: GitHub Actions job that runs scripts/check.sh on push / PR
docs/
  intent-and-change.md               Project Frame, future pressure, change + review loop, C08 Change Card CR-C08
  operations-specification.md        C02: specification of OP-01 .. OP-05, rules BR-01 .. BR-04 (baseline v0.4)
  c02-review.md                      C02: acceptance-gate check of each operation
  diagrams.md                        C02: use-case, state and activity diagrams
  c02-change-impact.md               C02: impact analysis of the approval change
  architecture-and-decisions.md      architecture sketch, ADR-001 .. ADR-009, C03 Part A, C05 Detailed Design
  c03-architecture.md                C03: drivers, alternatives, views, AS-IS -> TO-BE delta
  evidence-and-evolution.md          C01 spike, C02 evidence, C03 evidence, C04 note, C05 evidence, v0.3 change,
                                     C08 test cases, C09 Integration, CI and Release Record, C10 operations record,
                                     C11 validation plan (Czech)
  evidence/c09/                      C09 raw logs: red-first run, clean-clone check, smoke + migration, mutation check
  evidence/c10/                      C10 operational trials: client transcript, server log, helper scripts
  evidence/c11/                      C11 validation plan: test-data fixture and read-back scripts
  evidence/c12/                      C12 validation record (simulated run, see above)
  where-to-find-what.md              navigation map (Czech): decisions, drivers, operations -> docs, code, tests
  review.html                        C01 team review page (Czech, open in a browser)
  trace_confirm.py                   C03 Part A runtime trace of the Confirm conflict (throw-away database)
src/
  cinema/
    schema.sql                       tables + the partial unique index that ADR-004 rests on
    seed.sql                         demo users, movies, halls, seats
    seed.py                          random screenings + already-reserved seats
    main.py                          the FastAPI app: routes, validation, error -> status code (HTTP layer)
    reservations.py                  Reservation Management: the only code that changes Reservation state (ADR-008)
    lifecycle.py                     C05: pure lifecycle policy -- allowed transitions (and by which role), derived EXPIRED
    roles.py                         user roles: VIEWER, BOX_OFFICE, ADMIN
    availability.py                  definition of "occupied", no-orphan rule
    db.py                            connection, write transaction, schema + seed loading
    notifications.py                 NotificationService interface + browser implementation, notify()
    applog.py                        C10: one-line application log to stderr
  frontend/                          React + Vite UI (see its own README)
tests/
  test_double_booking_spike.py       the executed C01 spike
  test_c02_operations.py             C02 acceptance tests: every operation, v0.2 approval, concurrency
  test_api.py                        walking skeleton + error paths
  test_notifications.py              who gets notified, delivery, failure isolation
  test_architecture.py               C03: only reservations.py writes Reservation state
  test_lifecycle.py                  C05: unit tests of the lifecycle policy
  test_c05_transition.py             C05: transition path, atomicity and BR-02 conflict
  test_c09_pending_limit.py          C08/C09: TC-C08-01/02 and the 30-minute approval limit through API + SQLite
  test_c10_logging.py                C10: what the application log writes
```
