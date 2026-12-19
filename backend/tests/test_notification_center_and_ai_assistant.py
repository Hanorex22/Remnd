"""Tests for Smart Notification Center, Storage Cleanup, and Advanced AI Personal Assistant."""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'test_lifeos_notif_ai.db').as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.reminders import NotificationLog, Reminder, ReminderSchedule  # noqa: E402
from app.models.tasks import Task  # noqa: E402
from app.services.reminder_engine import cleanup_old_notifications, dispatch_notification  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    db_path = BACKEND_DIR / "test_lifeos_notif_ai.db"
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


def test_notification_center_actions_dedup_and_safe_cleanup(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "nc@lifeos.local", "username": "ncuser", "full_name": "NC User", "password": "Password123!"},
    )
    assert reg.status_code == 201
    user_id = reg.json()["user"]["id"]
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Create task + recurring daily reminder
    t = client.post("/api/v1/tasks", json={"title": "Finish Notification Task", "priority": "high"}, headers=headers).json()
    rem = client.post(
        "/api/v1/reminders",
        json={
            "title": "Daily Study Reminder",
            "task_id": t["id"],
            "reminder_date": "2026-12-15",
            "exact_time": "09:00",
            "repeat_interval_type": "daily",
            "repeat_interval_value": 1,
        },
        headers=headers,
    ).json()

    db = SessionLocal()
    try:
        rem_obj = db.query(Reminder).filter(Reminder.id == rem["id"]).first()
        # Dispatch with dedup_key twice -> must create only ONE log
        l1 = dispatch_notification(db, user_id, "Daily Study Reminder", "Time to study", reminder=rem_obj, dedup_key=f"{user_id}:daily:1")
        l2 = dispatch_notification(db, user_id, "Daily Study Reminder", "Time to study", reminder=rem_obj, dedup_key=f"{user_id}:daily:1")
        assert l1.id == l2.id
        # Second occurrence for acknowledge / done tests
        l3 = dispatch_notification(db, user_id, "Task Reminder", "Complete task", reminder=rem_obj, dedup_key=f"{user_id}:daily:2")
        db.commit()
        l1_id, l3_id = l1.id, l3.id
    finally:
        db.close()

    # Open returns exact view + record_id
    op = client.post(f"/api/v1/notifications/logs/{l1_id}/action", json={"action": "open"}, headers=headers)
    assert op.status_code == 200 and op.json()["view"] == "tasks" and op.json()["record_id"] == t["id"]

    # Dismiss l1 -> removed from active list, but recurring reminder stays active!
    dis = client.post(f"/api/v1/notifications/logs/{l1_id}/action", json={"action": "dismiss"}, headers=headers)
    assert dis.status_code == 200 and dis.json()["status"] == "dismissed"
    active_ids = [x["id"] for x in client.get("/api/v1/notifications/logs", headers=headers).json()]
    assert l1_id not in active_ids

    db = SessionLocal()
    try:
        rem_after = db.query(Reminder).filter(Reminder.id == rem["id"]).first()
        assert rem_after.is_active is True
        pending_sched = db.query(ReminderSchedule).filter(ReminderSchedule.reminder_id == rem["id"], ReminderSchedule.status == "pending").count()
        assert pending_sched >= 1
    finally:
        db.close()

    # Acknowledge l3, then Snooze 15m, then Done -> completes task
    ack = client.post(f"/api/v1/notifications/logs/{l3_id}/action", json={"action": "acknowledge"}, headers=headers)
    assert ack.status_code == 200 and ack.json()["status"] == "acknowledged"
    snz = client.post(f"/api/v1/notifications/logs/{l3_id}/action", json={"action": "snooze", "snooze_minutes": 15}, headers=headers)
    assert snz.status_code == 200 and snz.json()["status"] == "snoozed"
    done = client.post(f"/api/v1/notifications/logs/{l3_id}/action", json={"action": "done"}, headers=headers)
    assert done.status_code == 200 and done.json()["status"] == "acted"

    # Task is completed; clearing notification history must NOT delete task or reminder!
    db = SessionLocal()
    try:
        t_db = db.query(Task).filter(Task.id == t["id"]).first()
        assert t_db.status == "completed"
        old_log = db.query(NotificationLog).filter(NotificationLog.id == l1_id).first()
        old_log.created_at = datetime.now(timezone.utc) - timedelta(days=10)
        db.commit()
        cleaned = cleanup_old_notifications(db, user_id=user_id)
        assert cleaned >= 1
    finally:
        db.close()

    clr = client.delete("/api/v1/notifications/history", headers=headers)
    assert clr.status_code == 200
    assert client.get("/api/v1/tasks", headers=headers).json()["total"] >= 1


def test_ai_personal_assistant_context_confirmations_and_history(client: TestClient):
    login = client.post("/api/v1/auth/login", json={"email": "nc@lifeos.local", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Create a note & study plan for AI context
    client.post("/api/v1/notepad/notes", json={"title": "Python Tips", "content": "Use list comprehensions and type hints."}, headers=headers)
    client.post(
        "/api/v1/study/plans",
        json={"title": "React Basics", "raw_content": "React:\n- Components and Props", "start_date": "2026-12-15"},
        headers=headers,
    )

    # 1. Reminder creation requires confirmation
    c1 = client.post(
        "/api/v1/assistant/chat",
        json={"session_id": "s1", "message": "Remind me tomorrow at 10 AM to study React"},
        headers=headers,
    ).json()
    assert c1["pending_confirmation"] is not None
    conf_id = c1["pending_confirmation"]["action_id"]

    c2 = client.post(
        "/api/v1/assistant/chat",
        json={"session_id": "s1", "message": "Confirm", "confirm_action_id": conf_id},
        headers=headers,
    ).json()
    assert any(a["type"] == "create_reminder" for a in c2["actions_taken"])

    # 2. Summarize notes without modifying original
    c3 = client.post(
        "/api/v1/assistant/chat",
        json={"session_id": "s1", "message": "Summarize my notes about Python"},
        headers=headers,
    ).json()
    assert "Python Tips" in c3["reply"]

    # 3. Recommend resources & daily schedule
    c4 = client.post(
        "/api/v1/assistant/chat",
        json={"session_id": "s1", "message": "Recommend resources for today's study topics"},
        headers=headers,
    ).json()
    assert "https://" in c4["reply"]

    # 4. Sessions, action history, and regenerate
    sessions = client.get("/api/v1/assistant/sessions", headers=headers).json()
    assert any(s["session_id"] == "s1" for s in sessions)
    actions = client.get("/api/v1/assistant/actions", headers=headers).json()
    assert len(actions) >= 1
    regen = client.post("/api/v1/assistant/regenerate?session_id=s1", headers=headers)
    assert regen.status_code == 200
