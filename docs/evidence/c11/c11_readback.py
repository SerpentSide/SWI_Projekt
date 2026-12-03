"""C11 validation plan: independent read-back of the real product state (team only, never shown to a participant).

    python docs/evidence/c11/c11_readback.py --base http://127.0.0.1:8000 reservation 1460
    python docs/evidence/c11/c11_readback.py --base http://127.0.0.1:8000 user participant-a1@example.test

`reservation`: state, timestamps and seats of one reservation (GET /reservations/{id}) plus whether each of its
seats is occupied now (GET /screenings/{id}/availability). `user`: every reservation of the account with that
e-mail (POST /auth/login returns the id of an existing account; use it only for an e-mail that has already
logged in, otherwise it creates a new VIEWER), then GET /users/{id}/reservations.
The read-back goes through the API, i.e. the product's own effective state (an expired hold reads EXPIRED);
it does not trust what the participant saw on screen.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from c11_fixture import call  # noqa: E402


def show(base: str, reservation: dict) -> None:
    _, avail = call(base, "GET", f"/screenings/{reservation['screening_id']}/availability")
    occupied = {seat["id"]: seat["occupied"] for seat in avail["seats"]}
    print(json.dumps({k: reservation.get(k) for k in
                      ("id", "user_id", "screening_id", "state", "created_at", "confirmed_at", "pending_until", "cancelled_at")},
                     ensure_ascii=False))
    print("  seats:", ", ".join(f"{s['row_label']}{s['seat_number']} occupied={occupied.get(s['id'])}" for s in reservation["seats"]))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8000")
    parser.add_argument("kind", choices=["reservation", "user"])
    parser.add_argument("key")
    args = parser.parse_args()
    base = args.base.rstrip("/")
    if args.kind == "reservation":
        status, reservation = call(base, "GET", f"/reservations/{args.key}")
        if status != 200:
            raise SystemExit(f"{status} {reservation}")
        show(base, reservation)
    else:
        user_id = call(base, "POST", "/auth/login", {"email": args.key})[1]["user_id"]
        _, reservations = call(base, "GET", f"/users/{user_id}/reservations")
        print(f"user {args.key} id={user_id}: {len(reservations)} reservation(s)")
        for reservation in reservations:
            full = call(base, "GET", f"/reservations/{reservation['id']}")[1]
            show(base, full)


if __name__ == "__main__":
    main()
