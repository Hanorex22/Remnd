"""Tests for Global Delete, Bulk Delete, Recycle Bin, Restore, Permanent Delete, and Cascade Cleanup."""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'test_lifeos_del.db').as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    db_path = BACKEND_DIR / "test_lifeos_del.db"
    if db_path.exists():
        db_path.unlink()
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    if db_path.exists():
        db_path.unlink()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _auth(client: TestClient, email: str, username: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "full_name": username, "password": "Password123!"},
    )
    assert r.status_code == 201
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_study_plan_topic_delete_preserve_history_and_restore(client: TestClient):
    headers = _auth(client, "del1@lifeos.local", "del1")
    other_headers = _auth(client, "del2@lifeos.local", "del2")

    # Create study plan
    plan = client.post(
        "/api/v1/study/plans",
        json={
            "title": "Python Full Stack Study Plan",
            "raw_content": "Python:\n- Variables\n- Functions\n- Django",
            "start_date": "2026-12-15",
            "available_hours_per_day": 2,
        },
        headers=headers,
    ).json()
    plan_id = plan["id"]
    topics = [t for s in plan["subjects"] for t in s["topics"]]
    assert len(topics) >= 3

    # Complete first topic so it enters Work History
    client.patch(f"/api/v1/study/topics/{topics[0]['id']}", json={"is_completed": True}, headers=headers)
    hist_before = client.get("/api/v1/work-history", headers=headers).json()
    assert len(hist_before) >= 1

    # Delete a single topic
    dt = client.delete(f"/api/v1/study/topics/{topics[1]['id']}", headers=headers)
    assert dt.status_code == 200
    remaining = client.get(f"/api/v1/study/plans/{plan_id}", headers=headers).json()
    rem_ids = [t["id"] for s in remaining["subjects"] for t in s["topics"]]
    assert topics[1]["id"] not in rem_ids

    # Cross-user delete must fail with 404
    assert client.delete(f"/api/v1/study/plans/{plan_id}", headers=other_headers).status_code == 404

    # Delete study plan Option A (preserve Work History)
    dp = client.delete(f"/api/v1/study/plans/{plan_id}?delete_history=false", headers=headers)
    assert dp.status_code == 200
    assert len(client.get("/api/v1/study/plans", headers=headers).json()) == 0
    assert len(client.get("/api/v1/work-history", headers=headers).json()) >= 1

    # Verify Recycle Bin has the deleted study plan and Undo/Restore brings it back without duplicates
    rb = client.get("/api/v1/recycle-bin", headers=headers).json()
    assert any(i["id"] == plan_id and i["item_type"] == "study_plan" for i in rb["items"])

    rest = client.post(
        "/api/v1/recycle-bin/restore",
        json={"items": [{"id": plan_id, "item_type": "study_plan"}]},
        headers=headers,
    )
    assert rest.status_code == 200 and rest.json()["restored_count"] == 1
    assert len(client.get("/api/v1/study/plans", headers=headers).json()) == 1


def test_task_reminder_calendar_bulk_delete_and_permanent_purge(client: TestClient):
    login = client.post("/api/v1/auth/login", json={"email": "del1@lifeos.local", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Create 3 tasks + 1 recurring reminder + 1 calendar event
    t1 = client.post("/api/v1/tasks", json={"title": "Keep Me Task"}, headers=headers).json()
    t2 = client.post("/api/v1/tasks", json={"title": "Bulk Task A"}, headers=headers).json()
    t3 = client.post("/api/v1/tasks", json={"title": "Bulk Task B"}, headers=headers).json()

    rem = client.post(
        "/api/v1/reminders",
        json={
            "title": "Recurring Study Alert",
            "reminder_date": "2026-12-20",
            "exact_time": "09:00",
            "repeat_interval_type": "minutes",
            "repeat_interval_value": 15,
        },
        headers=headers,
    ).json()

    ev = client.post(
        "/api/v1/calendar/events",
        json={
            "title": "Project Work",
            "category": "study",
            "start_at": "2026-12-20T10:00:00Z",
            "end_at": "2026-12-20T11:00:00Z",
        },
        headers=headers,
    ).json()["event"]

    # Bulk delete t2, t3, rem, ev — leaving t1 untouched
    bulk = client.post(
        "/api/v1/recycle-bin/bulk-delete",
        json={
            "items": [
                {"id": t2["id"], "item_type": "task"},
                {"id": t3["id"], "item_type": "task"},
                {"id": rem["id"], "item_type": "reminder"},
                {"id": ev["id"], "item_type": "calendar_event"},
            ]
        },
        headers=headers,
    )
    assert bulk.status_code == 200 and bulk.json()["deleted_count"] == 4

    active_tasks = client.get("/api/v1/tasks", headers=headers).json()["items"]
    assert [t["id"] for t in active_tasks] == [t1["id"]]
    assert len(client.get("/api/v1/reminders", headers=headers).json()) == 0
    assert len(client.get("/api/v1/calendar/events", headers=headers).json()["events"]) == 0

    # Permanent delete one item and verify it cannot be restored
    perm = client.request(
        "DELETE",
        "/api/v1/recycle-bin/permanent",
        json={"items": [{"id": t2["id"], "item_type": "task"}]},
        headers=headers,
    )
    assert perm.status_code == 200 and perm.json()["permanently_deleted_count"] == 1
    rb_ids = [i["id"] for i in client.get("/api/v1/recycle-bin", headers=headers).json()["items"]]
    assert t2["id"] not in rb_ids

    # Empty remaining Recycle Bin
    emp = client.delete("/api/v1/recycle-bin/empty", headers=headers)
    assert emp.status_code == 200
    assert len(client.get("/api/v1/recycle-bin", headers=headers).json()["items"]) == 0
