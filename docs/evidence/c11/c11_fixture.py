"""C11 validation plan: prepare the test data for one session through the public HTTP API (no DB access).

Run against a FRESH local instance (see docs/evidence-and-evolution.md, "C11 - Plán validace", Reset):

    python docs/evidence/c11/c11_fixture.py --base http://127.0.0.1:8000

It picks the first screening that starts at least 24 h from now and has room for every task, then creates
  * F-PEND: a VIP (row J) request of viewer2@example.com, confirmed -> PENDING_APPROVAL (30-minute deadline),
  * F-CONF: a CONFIRMED reservation of viewer3@example.com in an ordinary row (to be cancelled in C/D),
and prints the internal fixture sheet (ids, seats, deadline). The sheet is for the team only; participant cards
get only the film, date, time and, where the story needs it, a reservation number.
Uses only the standard library.
"""

from __future__ import annotations

import argparse
import json
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Europe/Prague")


def call(base: str, method: str, path: str, body: dict | None = None, user_id: int | None = None):
    headers = {"Content-Type": "application/json"}
    if user_id is not None:
        headers["X-User-Id"] = str(user_id)
    req = urllib.request.Request(base + path, method=method, headers=headers,
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read() or b"null")


def leaves_orphan(occupied: list[bool]) -> bool:
    """The no-orphan rule (README): a free seat between two occupied ones; row ends count as occupied."""
    padded = [True, *occupied, True]
    return any(not padded[i] and padded[i - 1] and padded[i + 1] for i in range(1, len(padded) - 1))


def free_block(row: list[dict], size: int) -> list[dict] | None:
    """The leftmost `size` adjacent free seats whose booking keeps the row valid."""
    for start in range(len(row) - size + 1):
        block = row[start:start + size]
        if any(seat["occupied"] for seat in block):
            continue
        after = [seat["occupied"] or start <= i < start + size for i, seat in enumerate(row)]
        if not leaves_orphan(after):
            return block
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    base = parser.parse_args().base.rstrip("/")

    status, health = call(base, "GET", "/health")
    assert status == 200, f"API not running at {base}: {status} {health}"
    users = {email: call(base, "POST", "/auth/login", {"email": email})[1]["user_id"]
             for email in ("viewer2@example.com", "viewer3@example.com")}

    earliest = (datetime.now(UTC) + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _, screenings = call(base, "GET", "/screenings")
    for screening in screenings:
        if screening["starts_at"] < earliest:
            continue
        _, avail = call(base, "GET", f"/screenings/{screening['id']}/availability")
        rows: dict[str, list[dict]] = {}
        for seat in avail["seats"]:
            rows.setdefault(seat["row_label"], []).append(seat)
        vip = free_block(rows.get("J", []), 2)
        ordinary = [(label, free_block(row, 2)) for label, row in sorted(rows.items()) if label != "J"]
        ordinary = [(label, block) for label, block in ordinary if block]
        # rows the participants can still use: at least two ordinary rows left after F-CONF
        if vip and len(ordinary) >= 3:
            break
    else:
        raise SystemExit("No screening with enough free seats; reset the database (see the plan) and retry.")

    def reserve(user_email: str, seats: list[dict]) -> dict:
        user_id = users[user_email]
        status, created = call(base, "POST", "/reservations",
                               {"user_id": user_id, "screening_id": screening["id"], "seat_ids": [s["id"] for s in seats]})
        assert status == 201, (status, created)
        status, confirmed = call(base, "POST", f"/reservations/{created['reservation_id']}/confirm", user_id=user_id)
        assert status == 200, (status, confirmed)
        return call(base, "GET", f"/reservations/{created['reservation_id']}")[1]

    pending = reserve("viewer2@example.com", vip)
    confirmed = reserve("viewer3@example.com", ordinary[-1][1])
    starts = datetime.fromisoformat(screening["starts_at"].replace("Z", "+00:00")).astimezone(TZ)

    def seats(r: dict) -> str:
        return ", ".join(f"{s['row_label']}{s['seat_number']}" for s in r["seats"])

    def local(ts: str | None) -> str:
        return "-" if ts is None else datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(TZ).strftime("%H:%M:%S")

    print(f"Fixture sheet (INTERNAL), prepared {datetime.now(TZ):%Y-%m-%d %H:%M:%S} Europe/Prague, API {base}")
    print(f"  screening  id={screening['id']}  {screening['movie_title']}  {starts:%A %d. %m. %Y %H:%M}  {screening['hall_name']}")
    print(f"  F-PEND     reservation {pending['id']}  viewer2@example.com  seats {seats(pending)}  state {pending['state']}"
          f"  pending_until {local(pending['pending_until'])}")
    print(f"  F-CONF     reservation {confirmed['id']}  viewer3@example.com  seats {seats(confirmed)}  state {confirmed['state']}")
    print(f"  box office user_id={call(base, 'POST', '/auth/login', {'email': 'boxoffice@example.com'})[1]['user_id']}")


if __name__ == "__main__":
    main()
