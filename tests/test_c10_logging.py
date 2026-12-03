"""C10: the application log (cinema/applog.py) records what it should -- and only that.

Through the real API and a real SQLite file in tmp_path, like test_api.py. The database outage is the one
used in the C10 trial: the DB path is replaced by a directory, so sqlite3 cannot open it.
"""

from __future__ import annotations

import logging

import pytest
from fastapi.testclient import TestClient

import cinema.db
from cinema.db import reset_db
from cinema.main import app
from test_api import free_row, no_approval_seats


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(cinema.db, "DB_PATH", tmp_path / "cinema.sqlite3")
    reset_db()
    no_approval_seats()
    with TestClient(app) as c:
        yield c


def cinema_lines(caplog) -> list[str]:
    return [f"{r.levelname} {r.getMessage()}" for r in caplog.records if r.name == "cinema"]


def test_startup_and_shutdown_are_logged(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(cinema.db, "DB_PATH", tmp_path / "cinema.sqlite3")
    reset_db()
    with caplog.at_level(logging.INFO, logger="cinema"):
        with TestClient(app):
            pass
    lines = cinema_lines(caplog)
    assert any(line.startswith("INFO startup db=") and "action=opened" in line for line in lines)
    assert lines[-1].startswith("INFO shutdown db=")


def test_store_outage_is_logged_with_operation_and_type_and_nothing_is_written(client, tmp_path, monkeypatch, caplog):
    user_id = client.post("/auth/login", json={"email": "c10@example.test"}).json()["user_id"]
    screening_id, row = free_row(client)
    rid = client.post("/reservations", json={"user_id": user_id, "screening_id": screening_id,
                                             "seat_ids": [row[1], row[2]]}).json()["reservation_id"]
    real = cinema.db.DB_PATH
    outage = tmp_path / "outage"
    outage.mkdir()
    monkeypatch.setattr(cinema.db, "DB_PATH", outage)  # a directory: "unable to open database file"
    with caplog.at_level(logging.INFO, logger="cinema"):
        response = client.post(f"/reservations/{rid}/confirm")
    assert response.status_code == 500
    assert "check the reservation state" in response.json()["detail"]
    [line] = [line for line in cinema_lines(caplog) if "store_error" in line]
    assert line.startswith("ERROR store_error op=POST /reservations/{reservation_id}/confirm error=OperationalError")
    assert "at=db.py:" in line and "outcome=500" in line
    assert "c10@example.test" not in line

    monkeypatch.setattr(cinema.db, "DB_PATH", real)  # recovery: the draft was not touched
    assert client.get(f"/reservations/{rid}").json()["state"] == "DRAFT"
    assert client.post(f"/reservations/{rid}/confirm").json()["state"] == "CONFIRMED"


def test_business_rejection_and_success_are_not_logged(client, caplog):
    user_id = client.post("/auth/login", json={"email": "c10@example.test"}).json()["user_id"]
    screening_id, row = free_row(client)
    with caplog.at_level(logging.INFO, logger="cinema"):
        rid = client.post("/reservations", json={"user_id": user_id, "screening_id": screening_id,
                                                 "seat_ids": [row[1], row[2]]}).json()["reservation_id"]
        assert client.post(f"/reservations/{rid}/confirm").status_code == 200
        taken = client.post("/reservations", json={"user_id": user_id, "screening_id": screening_id,
                                                   "seat_ids": [row[2], row[3]]})
        assert taken.status_code == 409
    assert cinema_lines(caplog) == []


def test_box_office_decision_is_audited(client, caplog):
    conn = cinema.db.connect()
    try:
        conn.execute("UPDATE seats SET requires_approval = 1")
    finally:
        conn.close()
    viewer = client.post("/auth/login", json={"email": "c10@example.test"}).json()["user_id"]
    box_office = client.post("/auth/login", json={"email": "boxoffice@example.com"}).json()["user_id"]
    screening_id, row = free_row(client)
    rid = client.post("/reservations", json={"user_id": viewer, "screening_id": screening_id,
                                             "seat_ids": [row[1], row[2]]}).json()["reservation_id"]
    assert client.post(f"/reservations/{rid}/confirm").json()["state"] == "PENDING_APPROVAL"
    with caplog.at_level(logging.INFO, logger="cinema"):
        client.post(f"/reservations/{rid}/decision", json={"decision": "approve"}, headers={"X-User-Id": str(box_office)})
    assert cinema_lines(caplog) == [f"INFO decision reservation={rid} decision=approve by=BOX_OFFICE outcome=CONFIRMED"]
