"""Application log (C10): a few diagnostic and audit events, one line each, UTC timestamp first.

    2026-12-03T07:01:46Z ERROR cinema store_error op=POST /reservations/{reservation_id}/confirm error=...

What is logged, and why (decided in C10, docs/evidence-and-evolution.md "C10 - Operations and logs record"):
  * startup / shutdown of the API with what startup did to the database (created, columns added, screenings
    topped up) -- the only trace of a restart besides uvicorn's own lines, which carry no time;
  * store_error: the database could not be used (time, operation, error type, code location, outcome) --
    the diagnostic record of a technical failure;
  * decision: a box office approve / reject -- an audit trail of a staff action on someone else's reservation;
  * notification failures (notifications.notify) -- swallowed by design, so the log is their only trace.
Not logged: successful creates / confirms / cancels (the stored state is the record) and ordinary business
rejections (409 / 422 / 403 -- the API response is the record; logging them would be noise).
Never logged: e-mails, request bodies, passwords or tokens (none exist). Ids of reservations and roles are fine.

Output goes to stderr next to uvicorn's lines; level from CINEMA_LOG_LEVEL (default INFO).
"""

from __future__ import annotations

import logging
import os
import time

log = logging.getLogger("cinema")


def setup() -> logging.Logger:
    """Give the `cinema` logger its handler and format once (idempotent, safe under --reload and in tests)."""
    if not any(getattr(h, "_cinema", False) for h in log.handlers):
        handler = logging.StreamHandler()
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s", "%Y-%m-%dT%H:%M:%SZ")
        formatter.converter = time.gmtime
        handler.setFormatter(formatter)
        handler._cinema = True  # type: ignore[attr-defined]
        log.addHandler(handler)
    log.setLevel(os.environ.get("CINEMA_LOG_LEVEL", "INFO").upper())
    return log
