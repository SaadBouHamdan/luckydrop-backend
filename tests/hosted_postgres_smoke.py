"""Opt-in hosted PostgreSQL smoke test.

Run only against a disposable/fresh hosted database while the API is available
at HOSTED_SMOKE_API_URL (defaults to http://127.0.0.1:8765).
"""
import json
import os
import time
from datetime import datetime, timezone
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sqlalchemy import select

from app.config import settings
from app.database import SessionLocal
from app.models import User


BASE_URL = os.getenv("HOSTED_SMOKE_API_URL", "http://127.0.0.1:8765")


def call(method, path, payload=None, token=None, expected=200):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = Request(
        f"{BASE_URL}{path}",
        data=json.dumps(payload).encode() if payload is not None else None,
        headers=headers,
        method=method,
    )
    try:
        with urlopen(request, timeout=30) as response:
            body = json.loads(response.read() or b"{}")
            if response.status != expected:
                raise AssertionError(f"{method} {path}: expected {expected}, got {response.status}")
            return body
    except HTTPError as error:
        body = json.loads(error.read() or b"{}")
        if error.code != expected:
            raise AssertionError(f"{method} {path}: expected {expected}, got {error.code}: {body}") from error
        return body


def main():
    if not settings.database_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("Hosted smoke test refused: DATABASE_URL is not PostgreSQL")

    suffix = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S%f")
    password = f"Qa-{suffix}-password"
    admin_email = f"qa-admin-{suffix}@example.com"
    user_email = f"qa-user-{suffix}@example.com"
    other_email = f"qa-other-{suffix}@example.com"

    assert call("GET", "/api/health") == {"status": "ok"}
    admin_auth = call("POST", "/api/auth/register", {"full_name": "QA Admin", "email": admin_email, "password": password}, expected=201)
    user_auth = call("POST", "/api/auth/register", {"full_name": "QA User", "email": user_email, "password": password}, expected=201)
    other_auth = call("POST", "/api/auth/register", {"full_name": "QA Other", "email": other_email, "password": password}, expected=201)
    user_token = user_auth["access_token"]
    other_token = other_auth["access_token"]

    assert call("GET", "/api/auth/me", token=user_token)["email"] == user_email
    assert call("POST", "/api/auth/login", {"email": user_email.upper(), "password": password})["user"]["email"] == user_email
    call("GET", "/api/admin/prizes", token=user_token, expected=403)

    with SessionLocal() as db:
        admin = db.scalar(select(User).where(User.email == admin_email))
        admin.role = "admin"
        db.commit()
    admin_token = admin_auth["access_token"]
    assert call("GET", "/api/auth/me", token=admin_token)["role"] == "admin"

    main_prize = call("POST", "/api/admin/prizes", {
        "slug": f"qa-full-{suffix}", "title": "QA PostgreSQL Full Draw", "subtitle": "Hosted smoke test",
        "price_per_entry": "1.25", "total_entries": 3,
    }, token=admin_token, expected=201)
    prize_id = main_prize["id"]
    edited = call("PUT", f"/api/admin/prizes/{prize_id}", {"subtitle": "Edited hosted smoke test"}, token=admin_token)
    assert edited["subtitle"] == "Edited hosted smoke test"
    assert call("GET", f"/api/prizes/{prize_id}")["id"] == prize_id

    first = call("POST", "/api/entries", {"prize_id": prize_id, "quantity": 2}, token=user_token, expected=201)
    last = call("POST", "/api/entries", {"prize_id": prize_id, "quantity": 1}, token=other_token, expected=201)
    assert first["entry_numbers"] == [1, 2] and last["entry_numbers"] == [3]
    call("POST", "/api/entries", {"prize_id": prize_id, "quantity": 1}, token=user_token, expected=409)
    assert prize_id not in {prize["id"] for prize in call("GET", "/api/prizes")}
    assert {entry["entry_number"] for entry in call("GET", f"/api/admin/prizes/{prize_id}/entries", token=admin_token)} == {1, 2, 3}
    assert {entry["entry_number"] for entry in call("GET", "/api/entries", token=user_token)} >= {1, 2}
    assert {entry["entry_number"] for entry in call("GET", "/api/entries", token=other_token)} >= {3}

    assert call("POST", f"/api/admin/prizes/{prize_id}/ready", token=admin_token)["status"] == "ready"
    winner = call("POST", f"/api/admin/prizes/{prize_id}/winner", token=admin_token)
    assert winner["winning_entry_number"] in {1, 2, 3}
    call("POST", f"/api/admin/prizes/{prize_id}/winner", token=admin_token, expected=409)
    viewer_one = call("GET", f"/api/draws/{prize_id}/status")
    viewer_two = call("GET", f"/api/draws/{prize_id}/status")
    assert viewer_one["reveal_started_at"] == viewer_two["reveal_started_at"]
    assert viewer_one["winning_entry_number"] is None
    time.sleep(8)
    completed = call("GET", f"/api/draws/{prize_id}/status")
    assert completed["status"] == "completed"
    assert completed["winning_entry_number"] == winner["winning_entry_number"]
    assert prize_id in {item["prize_id"] for item in call("GET", "/api/winners")}

    deletable = call("POST", "/api/admin/prizes", {
        "slug": f"qa-delete-{suffix}", "title": "QA Delete Prize", "subtitle": "", "price_per_entry": "1.00", "total_entries": 5,
    }, token=admin_token, expected=201)
    call("DELETE", f"/api/admin/prizes/{deletable['id']}", token=admin_token)

    archivable = call("POST", "/api/admin/prizes", {
        "slug": f"qa-archive-{suffix}", "title": "QA Archive Prize", "subtitle": "", "price_per_entry": "1.00", "total_entries": 5,
    }, token=admin_token, expected=201)
    call("POST", "/api/entries", {"prize_id": archivable["id"], "quantity": 1}, token=user_token, expected=201)
    call("DELETE", f"/api/admin/prizes/{archivable['id']}", token=admin_token, expected=409)
    archived = call("POST", f"/api/admin/prizes/{archivable['id']}/archive", token=admin_token)
    assert archived["status"] == "archived"
    assert archivable["id"] not in {prize["id"] for prize in call("GET", "/api/prizes")}
    assert any(entry["prize_id"] == archivable["id"] for entry in call("GET", "/api/entries", token=user_token))

    print({
        "passed": True,
        "admin_email": admin_email,
        "user_email": user_email,
        "other_email": other_email,
        "completed_prize_id": prize_id,
        "archived_prize_id": archivable["id"],
        "winning_entry_number": winner["winning_entry_number"],
    })


if __name__ == "__main__":
    main()
