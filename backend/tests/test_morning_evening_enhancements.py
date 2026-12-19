"""Tests for Morning Personal Assistant follow-ups, Nightly Review checkpoints, optional carry-forward, and next-day scheduling."""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'test_lifeos_enh.db').as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.reminders import NotificationLog  # noqa: E402
from app.services.scheduler import _check_daily_briefings  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    db_path = BACKEND_DIR / "test_lifeos_enh.db"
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


def test_morning_and_evening_notification_repeats_and_stop_gates(client: TestClient):
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "notif@lifeos.local", "username": "notifuser", "full_name": "Notif User", "password": "Password123!"},
    )
    assert reg.status_code == 201
    notif_user_id = reg.json()["user"]["id"]
    headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}

    # Configure morning: 06:00, every 15m, max 4; evening: 21:00, every 15m, max 4, UTC
    upd = client.patch(
        "/api/v1/settings",
        json={
            "timezone": "UTC",
            "morning_notification_enabled": True,
            "morning_briefing_time": "06:00",
            "morning_first_reminder_time": "06:00",
            "morning_repeat_enabled": True,
            "morning_repeat_interval_minutes": 15,
            "morning_max_attempts": 4,
            "morning_end_time": "08:00",
            "morning_stop_on_ack": True,
            "evening_notification_enabled": True,
            "evening_review_time": "21:00",
            "evening_repeat_enabled": True,
            "evening_repeat_interval_minutes": 15,
            "evening_max_attempts": 4,
            "evening_end_time": "23:00",
            "evening_stop_on_complete": True,
            "intention_enabled": False,
            "quiet_hours_enabled": False,
        },
        headers=headers,
    )
    assert upd.status_code == 200

    db = SessionLocal()
    try:
        # 1. Morning 06:00 arrives
        t_0600 = datetime(2026, 12, 10, 6, 0, tzinfo=timezone.utc)
        _check_daily_briefings(now_utc=t_0600, db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "morning_briefing", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 1
        )
        # Duplicate tick at 06:01 must NOT send duplicate
        _check_daily_briefings(now_utc=datetime(2026, 12, 10, 6, 1, tzinfo=timezone.utc), db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "morning_briefing", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 1
        )
        # 2. Morning follow-up at 06:15 arrives if not acknowledged
        _check_daily_briefings(now_utc=datetime(2026, 12, 10, 6, 15, tzinfo=timezone.utc), db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "morning_briefing", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 2
        )
    finally:
        db.close()

    # 3. Acknowledge morning briefing -> stops further morning reminders for that day
    ack = client.post("/api/v1/briefings/morning/acknowledge?date=2026-12-10", headers=headers)
    assert ack.status_code == 200 and ack.json()["acknowledged"] is True

    db = SessionLocal()
    try:
        _check_daily_briefings(now_utc=datetime(2026, 12, 10, 6, 30, tzinfo=timezone.utc), db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "morning_briefing", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 2
        )
        # 4 & 5. Evening 21:00 and 21:15 follow-up arrive when review is incomplete
        _check_daily_briefings(now_utc=datetime(2026, 12, 10, 21, 0, tzinfo=timezone.utc), db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "evening_review", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 1
        )
        _check_daily_briefings(now_utc=datetime(2026, 12, 10, 21, 15, tzinfo=timezone.utc), db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "evening_review", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 2
        )
    finally:
        db.close()

    # 6. Save review -> stops further evening notifications for that day
    sub = client.post(
        "/api/v1/briefings/evening/submit",
        json={"review_date": "2026-12-10", "accomplishments": "Done", "difficulties": "None", "improvements": "Focus", "carry_forward_notes": "None"},
        headers=headers,
    )
    assert sub.status_code == 200

    db = SessionLocal()
    try:
        _check_daily_briefings(now_utc=datetime(2026, 12, 10, 21, 30, tzinfo=timezone.utc), db=db)
        assert (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == notif_user_id, NotificationLog.channel == "evening_review", NotificationLog.title.contains("2026-12-10"))
            .count()
            == 2
        )
    finally:
        db.close()


def test_nightly_review_checklist_checkpoints_and_intelligent_next_day_schedule(client: TestClient):
    login = client.post("/api/v1/auth/login", json={"email": "notif@lifeos.local", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    today_str = "2026-12-11"
    tomorrow_str = "2026-12-12"

    # Create 3 tasks for today
    t1 = client.post("/api/v1/tasks", json={"title": "React Lesson", "due_date": f"{today_str}T09:00:00Z", "estimated_minutes": 45}, headers=headers).json()
    t2 = client.post("/api/v1/tasks", json={"title": "JavaScript Practice", "due_date": f"{today_str}T11:00:00Z", "estimated_minutes": 45, "priority": "high"}, headers=headers).json()
    t3 = client.post("/api/v1/tasks", json={"title": "Machine Learning Notes", "due_date": f"{today_str}T14:00:00Z", "estimated_minutes": 60}, headers=headers).json()

    # Create existing calendar appointment tomorrow 08:00-10:00
    client.post(
        "/api/v1/calendar/events",
        json={"title": "Existing Morning Class", "category": "study", "start_at": f"{tomorrow_str}T08:00:00Z", "end_at": f"{tomorrow_str}T10:00:00Z"},
        headers=headers,
    )

    # Submit review: t1=Yes, t2=Partially (preserve remaining work), t3=No (unselected for carry-forward) + 4 checkpoints
    sub = client.post(
        "/api/v1/briefings/evening/submit",
        json={
            "review_date": today_str,
            "accomplishments": "Completed React",
            "difficulties": "Time",
            "improvements": "Start earlier",
            "carry_forward_notes": "Finish JS practice",
            "activity_statuses": [
                {"id": t1["id"], "item_type": "task", "title": t1["title"], "review_status": "completed"},
                {"id": t2["id"], "item_type": "task", "title": t2["title"], "review_status": "partially_completed", "remaining_work": "Finish async/await exercises"},
                {"id": t3["id"], "item_type": "task", "title": t3["title"], "review_status": "not_completed"},
            ],
            "checkpoint_answers": {
                "high_priority": "partially",
                "planned_study": "yes",
                "personal_goals": "yes",
                "planned_work": "partially",
            },
            "carry_forward_selections": [{"id": t2["id"], "item_type": "task", "title": t2["title"], "duration_minutes": 45}],
        },
        headers=headers,
    )
    assert sub.status_code == 200

    # Verify t2 is in_progress with remaining_work note preserved, and t3 is NOT deleted
    tasks_now = {t["id"]: t for t in client.get("/api/v1/tasks", headers=headers).json()["items"]}
    assert tasks_now[t1["id"]]["status"] == "completed"
    assert tasks_now[t2["id"]]["status"] == "in_progress"
    assert "Finish async/await exercises" in tasks_now[t2["id"]]["notes"]
    assert t3["id"] in tasks_now and tasks_now[t3["id"]]["status"] == "not_started"

    # Propose tomorrow's schedule ONLY for t2 (t3 was NOT selected, so t3 remains untouched)
    prop = client.post(
        "/api/v1/briefings/evening/propose-schedule",
        json={
            "target_date": tomorrow_str,
            "items": [{"id": t2["id"], "item_type": "task", "title": t2["title"], "duration_minutes": 45, "priority": "high", "remaining_work": "Finish async/await exercises"}],
        },
        headers=headers,
    )
    assert prop.status_code == 200
    prop_data = prop.json()
    assert len(prop_data["proposed_slots"]) == 1
    # Must avoid 08:00-10:00 existing event -> proposed at >= 10:10
    assert prop_data["proposed_slots"][0]["start_time"] >= "10:00"

    # Approve schedule and verify no duplicate tasks are created
    app_res = client.post(
        "/api/v1/briefings/evening/approve-schedule",
        json={"target_date": tomorrow_str, "review_date": today_str, "slots": prop_data["proposed_slots"]},
        headers=headers,
    )
    assert app_res.status_code == 200

    all_tasks_after = client.get("/api/v1/tasks", headers=headers).json()["items"]
    assert len([t for t in all_tasks_after if t["id"] == t2["id"]]) == 1
    assert tasks_now[t3["id"]]["due_date"].startswith(today_str)  # t3 remained unchanged
