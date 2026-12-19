"""Tests for Advanced Notepad, Individual Note Reminders, Study Resources, and Morning Daily Intention."""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'test_lifeos_mod3.db').as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.reminders import NotificationLog  # noqa: E402
from app.services.reminder_engine import process_due_reminders  # noqa: E402
from app.services.scheduler import _check_daily_briefings  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    db_path = BACKEND_DIR / "test_lifeos_mod3.db"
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


def test_notepad_folders_autosave_and_individual_reminders(client: TestClient):
    headers = _auth(client, "np@lifeos.local", "npuser")

    # Create folder and 3 notes
    folder = client.post("/api/v1/notepad/folders", json={"name": "Projects"}, headers=headers).json()
    n1 = client.post("/api/v1/notepad/notes", json={"title": "Project Ideas", "content": "Idea 1", "folder_id": folder["id"]}, headers=headers).json()
    n2 = client.post("/api/v1/notepad/notes", json={"title": "Python Important Notes", "content": "Decorators and generators"}, headers=headers).json()
    n3 = client.post("/api/v1/notepad/notes", json={"title": "College Meeting Notes", "content": "Agenda"}, headers=headers).json()

    # All new notes default to reminder OFF (None)
    assert n1["reminder"] is None
    assert n2["reminder"] is None
    assert n3["reminder"] is None

    # Autosave update + word/char count
    upd = client.patch(
        f"/api/v1/notepad/notes/{n2['id']}",
        json={"content": "Decorators, generators, and async IO in Python", "save_snapshot": True},
        headers=headers,
    ).json()
    assert upd["word_count"] == 7
    assert len(upd["version_history"]) == 1

    # Deleting folder must NOT delete notes inside it
    df = client.delete(f"/api/v1/notepad/folders/{folder['id']}", headers=headers)
    assert df.status_code == 200
    all_notes = client.get("/api/v1/notepad/notes", headers=headers).json()
    assert any(x["id"] == n1["id"] and x["folder_id"] is None for x in all_notes)

    # Enable reminder ONLY for n2 (past date so it fires immediately)
    rem_res = client.put(
        f"/api/v1/notepad/notes/{n2['id']}/reminder",
        json={
            "enabled": True,
            "reminder_date": "2020-01-01",
            "exact_time": "08:00",
            "repeat_interval_type": "minutes",
            "repeat_interval_value": 15,
        },
        headers=headers,
    )
    assert rem_res.status_code == 200 and rem_res.json()["enabled"] is True

    db = SessionLocal()
    try:
        fired = process_due_reminders(db, now_utc=datetime.now(timezone.utc))
        assert fired >= 1
        logs = db.query(NotificationLog).filter(NotificationLog.body.contains("Decorators")).all()
        assert len(logs) == 1
        assert "Python Important Notes" in logs[0].title
    finally:
        db.close()

    # AI suggestion never overwrites original note
    ai = client.post(f"/api/v1/notepad/notes/{n2['id']}/ai", json={"action": "summarize"}, headers=headers).json()
    assert ai["requires_approval"] is True
    n2_after = [x for x in client.get("/api/v1/notepad/notes", headers=headers).json() if x["id"] == n2["id"]][0]
    assert n2_after["content"] == "Decorators, generators, and async IO in Python"

    # Duplicate note detection & version restore
    dup = client.post(f"/api/v1/notepad/notes/{n2['id']}/duplicate", headers=headers).json()
    dups = client.get("/api/v1/notepad/notes/duplicates", headers=headers).json()
    assert len(dups["duplicate_groups"]) >= 1
    restored = client.post(f"/api/v1/notepad/notes/{n2['id']}/restore-version", json={"index": 0}, headers=headers)
    assert restored.status_code == 200
    assert restored.json()["content"] == "Decorators and generators"
    assert dup["reminder"] is None


def test_study_resources_per_topic_date_and_approval(client: TestClient):
    login = client.post("/api/v1/auth/login", json={"email": "np@lifeos.local", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    np_user_id = login.json()["user"]["id"]

    plan = client.post(
        "/api/v1/study/plans",
        json={
            "title": "React & Python Path",
            "raw_content": "React:\n- Introduction to React\n- Components and Props\nPython:\n- JavaScript Arrays",
            "start_date": "2026-12-20",
            "available_hours_per_day": 1.0,
            "daily_task_limit": 1,
        },
        headers=headers,
    ).json()

    resources = client.get(f"/api/v1/study/plans/{plan['id']}/resources", headers=headers).json()
    assert len(resources) >= 3
    # Different topics on different scheduled dates have distinct resource titles
    dates = {r["scheduled_date"] for r in resources}
    assert len(dates) >= 2
    assert all(r["pricing_tier"] in {"Completely Free", "Free Course", "Free with Optional Paid Features", "Freemium", "Paid"} for r in resources)

    first_res = resources[0]
    # Save resource to Notepad
    saved = client.post(f"/api/v1/study/resources/{first_res['id']}/save-to-notes", headers=headers)
    assert saved.status_code == 201

    # Approve suggested task (prevents duplicates)
    app_t = client.post(
        f"/api/v1/study/resources/{first_res['id']}/approve-tasks",
        json={"tasks": [{"title": "Build a simple counter app", "priority": "high", "estimated_minutes": 30}]},
        headers=headers,
    ).json()
    assert app_t["created_count"] == 1
    dup_t = client.post(
        f"/api/v1/study/resources/{first_res['id']}/approve-tasks",
        json={"tasks": [{"title": "Build a simple counter app", "priority": "high", "estimated_minutes": 30}]},
        headers=headers,
    ).json()
    assert dup_t["created_count"] == 0 and len(dup_t["skipped_duplicates"]) == 1

    # Replace resource recommendation
    rep = client.post(f"/api/v1/study/resources/{first_res['id']}/replace", headers=headers)
    assert rep.status_code == 200
    assert rep.json()["url"] != first_res["url"]


def test_morning_daily_intention_notifications_conversion_and_nightly_review(client: TestClient):
    login = client.post("/api/v1/auth/login", json={"email": "np@lifeos.local", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    np_user_id = login.json()["user"]["id"]

    client.patch(
        "/api/v1/settings",
        json={
            "timezone": "UTC",
            "morning_notification_enabled": False,
            "evening_notification_enabled": False,
            "intention_enabled": True,
            "intention_time": "06:15",
            "intention_repeat_enabled": True,
            "intention_repeat_interval_minutes": 15,
            "intention_max_attempts": 3,
            "intention_end_time": "08:30",
            "quiet_hours_enabled": False,
        },
        headers=headers,
    )

    db = SessionLocal()
    try:
        # 06:15 initial + 06:30 follow-up fire when unanswered
        _check_daily_briefings(now_utc=datetime(2026, 12, 21, 6, 15, tzinfo=timezone.utc), db=db)
        _check_daily_briefings(now_utc=datetime(2026, 12, 21, 6, 30, tzinfo=timezone.utc), db=db)
        int_logs = db.query(NotificationLog).filter(
            NotificationLog.user_id == np_user_id,
            NotificationLog.channel == "daily_intention",
            NotificationLog.title.contains("2026-12-21"),
        ).all()
        assert len(int_logs) == 2
    finally:
        db.close()

    # Save intention -> stops follow-up notifications for that day
    saved = client.post(
        "/api/v1/intentions/today",
        json={"intention_date": "2026-12-21", "raw_text": "- Complete React lesson 5\n- Practice JavaScript"},
        headers=headers,
    )
    assert saved.status_code == 200
    goals = saved.json()["goals"]
    assert len(goals) == 2

    db = SessionLocal()
    try:
        _check_daily_briefings(now_utc=datetime(2026, 12, 21, 6, 45, tzinfo=timezone.utc), db=db)
        int_logs_after = db.query(NotificationLog).filter(
            NotificationLog.user_id == np_user_id,
            NotificationLog.channel == "daily_intention",
            NotificationLog.title.contains("2026-12-21"),
        ).all()
        assert len(int_logs_after) == 2
    finally:
        db.close()

    # Convert intention to tasks (requires approval)
    conv = client.post(
        "/api/v1/intentions/today/convert-to-tasks",
        json={"intention_date": "2026-12-21", "raw_text": "- Complete React lesson 5\n- Practice JavaScript"},
        headers=headers,
    ).json()
    assert len(conv["suggestions"]) == 2
    app_tasks = client.post(
        "/api/v1/intentions/today/approve-tasks",
        json={"intention_date": "2026-12-21", "tasks": conv["suggestions"]},
        headers=headers,
    ).json()
    assert app_tasks["created_count"] == 2

    # End-of-day intention review: goal 1 = yes, goal 2 = partially -> 50%
    rev = client.post(
        "/api/v1/intentions/today/review",
        json={
            "intention_date": "2026-12-21",
            "items": [{"id": goals[0]["id"], "status": "yes"}, {"id": goals[1]["id"], "status": "partially"}],
        },
        headers=headers,
    ).json()
    assert rev["completion_percentage"] == 50

    # Carry forward only goal 2
    cf = client.post(
        "/api/v1/intentions/today/carry-forward",
        json={"intention_date": "2026-12-21", "target_date": "2026-12-22", "goal_ids": [goals[1]["id"]]},
        headers=headers,
    ).json()
    assert cf["carried_forward_count"] == 1
