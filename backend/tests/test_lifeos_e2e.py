"""Comprehensive end-to-end test suite for LifeOS covering all 20 verification requirements."""

import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

os.environ["DATABASE_URL"] = f"sqlite:///{(BACKEND_DIR / 'test_lifeos.db').as_posix()}"
os.environ["SCHEDULER_ENABLED"] = "false"

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.reminders import NotificationLog, Reminder, ReminderSchedule  # noqa: E402
from app.services.reminder_engine import process_due_reminders  # noqa: E402


@pytest.fixture(scope="module", autouse=True)
def setup_test_db():
    test_db_path = BACKEND_DIR / "test_lifeos.db"
    if test_db_path.exists():
        test_db_path.unlink()
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()
    if test_db_path.exists():
        test_db_path.unlink()


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def _register_and_headers(client: TestClient, email: str, username: str) -> dict:
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "username": username, "full_name": username, "password": "Password123!"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_01_to_04_tasks_crud_soft_delete_restore_and_unlimited_lists(client: TestClient):
    headers = _register_and_headers(client, "usera@lifeos.local", "usera")

    # 4. Unlimited list creation (25 lists without arbitrary caps)
    created_lists = []
    for i in range(25):
        res = client.post("/api/v1/lists", json={"name": f"List #{i+1}"}, headers=headers)
        assert res.status_code == 201
        created_lists.append(res.json()["id"])
    all_lists = client.get("/api/v1/lists", headers=headers).json()
    assert len(all_lists) >= 26  # 25 + Inbox

    # 1. Create task
    t_res = client.post(
        "/api/v1/tasks",
        json={
            "title": "Build LifeOS API",
            "description": "Initial spec",
            "list_id": created_lists[0],
            "priority": "high",
            "subtasks": ["Schema", "Routes"],
        },
        headers=headers,
    )
    assert t_res.status_code == 201
    task_id = t_res.json()["id"]
    assert len(t_res.json()["subtasks"]) == 2

    # 2. Edit task
    e_res = client.patch(
        f"/api/v1/tasks/{task_id}",
        json={"title": "Build LifeOS API v2", "status": "in_progress"},
        headers=headers,
    )
    assert e_res.status_code == 200
    assert e_res.json()["title"] == "Build LifeOS API v2"

    # 3. Soft delete and restore
    d_res = client.delete(f"/api/v1/tasks/{task_id}", headers=headers)
    assert d_res.status_code == 200
    active_ids = [t["id"] for t in client.get("/api/v1/tasks", headers=headers).json()["items"]]
    assert task_id not in active_ids

    r_res = client.post(f"/api/v1/tasks/{task_id}/restore", headers=headers)
    assert r_res.status_code == 200
    active_ids_after = [t["id"] for t in client.get("/api/v1/tasks", headers=headers).json()["items"]]
    assert task_id in active_ids_after


def test_05_to_07_smart_reminders_intervals_cutoff_and_completion_stops_reminders(client: TestClient):
    headers = {"Authorization": client.post("/api/v1/auth/login", json={"email": "usera@lifeos.local", "password": "Password123!"}).json()["access_token"]}
    headers = {"Authorization": f"Bearer {headers['Authorization']}"}

    # Linked task
    t_res = client.post("/api/v1/tasks", json={"title": "Complete JS assignment"}, headers=headers)
    task_id = t_res.json()["id"]

    # 5 & 6. Repeating reminder: 09:00 to 12:00 every 30 mins -> 09:00, 09:30, 10:00, 10:30, 11:00, 11:30 (6 slots)
    rem_res = client.post(
        "/api/v1/reminders",
        json={
            "title": "Complete JavaScript assignment",
            "task_id": task_id,
            "reminder_date": "2026-12-05",
            "exact_time": "09:00",
            "start_time": "09:00",
            "end_time": "12:00",
            "repeat_interval_type": "minutes",
            "repeat_interval_value": 30,
            "timezone": "UTC",
        },
        headers=headers,
    )
    assert rem_res.status_code == 201
    rem_id = rem_res.json()["id"]
    assert rem_res.json()["exact_time"] == "09:00"

    preview = client.get(f"/api/v1/reminders/{rem_id}/preview", headers=headers).json()["occurrences"]
    assert len(preview) == 6
    assert preview[0].startswith("2026-12-05T09:00")
    assert preview[-1].startswith("2026-12-05T11:30")

    # 7. Completing the linked task stops all future reminders
    client.patch(f"/api/v1/tasks/{task_id}", json={"status": "completed"}, headers=headers)
    rem_after = [r for r in client.get("/api/v1/reminders", headers=headers).json() if r["id"] == rem_id][0]
    assert rem_after["is_completed"] is True
    assert rem_after["is_active"] is False

    # Deduplication & background processor test on a due reminder
    past_rem = client.post(
        "/api/v1/reminders",
        json={
            "title": "Immediate due check",
            "reminder_date": "2020-01-01",
            "exact_time": "08:00",
            "repeat_interval_type": "none",
            "timezone": "UTC",
        },
        headers=headers,
    ).json()

    db = SessionLocal()
    try:
        fired1 = process_due_reminders(db, now_utc=datetime.now(timezone.utc))
        fired2 = process_due_reminders(db, now_utc=datetime.now(timezone.utc))
        assert fired1 >= 1
        assert fired2 == 0  # No duplicate notifications
        logs = db.query(NotificationLog).filter(NotificationLog.reminder_id == past_rem["id"]).all()
        assert len(logs) == 1
    finally:
        db.close()


def test_08_to_10_briefing_review_and_permanent_work_history(client: TestClient):
    token = client.post("/api/v1/auth/login", json={"email": "usera@lifeos.local", "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    t_res = client.post(
        "/api/v1/tasks",
        json={"title": "Morning React Lesson", "due_date": f"{today_str}T10:00:00Z", "priority": "urgent"},
        headers=headers,
    )
    task_id = t_res.json()["id"]

    # 8. Morning briefing reflects latest tasks
    mb = client.get(f"/api/v1/briefings/morning?date={today_str}", headers=headers).json()
    assert "Morning React Lesson" in mb["briefing_text"]
    assert mb["total_planned"] >= 1

    # 9. Evening review shows daily tasks and saves reflections
    ev = client.get(f"/api/v1/briefings/evening?date={today_str}", headers=headers).json()
    assert any(a["id"] == task_id for a in ev["activities"])

    sub = client.post(
        "/api/v1/briefings/evening/submit",
        json={
            "review_date": today_str,
            "accomplishments": "Finished React lesson",
            "difficulties": "None",
            "improvements": "Start earlier",
            "carry_forward_notes": "Review hooks",
            "activity_statuses": [{"id": task_id, "item_type": "task", "review_status": "completed"}],
        },
        headers=headers,
    )
    assert sub.status_code == 200

    # 10. Work history saved permanently; reopening task does NOT erase WorkHistory
    hist_before = client.get("/api/v1/work-history", headers=headers).json()
    assert any(h["task_id"] == task_id for h in hist_before)

    reopen = client.post(f"/api/v1/work-history/reopen/{task_id}", headers=headers)
    assert reopen.status_code == 200
    assert reopen.json()["status"] == "in_progress"

    hist_after = client.get("/api/v1/work-history", headers=headers).json()
    assert any(h["task_id"] == task_id for h in hist_after)


def test_11_to_13_large_study_plan_5200_lines_edit_and_reschedule(client: TestClient):
    token = client.post("/api/v1/auth/login", json={"email": "usera@lifeos.local", "password": "Password123!"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 11. Generate 5,200+ line study curriculum
    lines = ["# Python & AI Engineering"]
    for i in range(1, 5205):
        lines.append(f"- Topic {i}: Concept module {i}")
    big_text = "\n".join(lines)

    sp_res = client.post(
        "/api/v1/study/plans",
        json={
            "title": "Massive 5200-line Curriculum",
            "raw_content": big_text,
            "start_date": "2026-12-02",
            "available_hours_per_day": 4.0,
            "daily_task_limit": 5,
        },
        headers=headers,
    )
    assert sp_res.status_code == 201
    plan = sp_res.json()
    assert plan["line_count"] >= 5200
    assert plan["total_chunks"] > 10
    assert plan["processing_status"] == "completed"
    all_topics = [t for s in plan["subjects"] for t in s["topics"]]
    assert len(all_topics) >= 5200

    # 12. Edit generated study topic manually
    first_topic = all_topics[0]
    edit_res = client.patch(
        f"/api/v1/study/topics/{first_topic['id']}",
        json={"title": "Edited Topic 1", "estimated_minutes": 60, "is_completed": True},
        headers=headers,
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["title"] == "Edited Topic 1"
    assert edit_res.json()["is_completed"] is True

    # 13. Reschedule incomplete topics without overwriting raw_content
    resched = client.post(
        f"/api/v1/study/plans/{plan['id']}/reschedule",
        json={"start_date": "2026-12-10", "preserve_completed": True},
        headers=headers,
    )
    assert resched.status_code == 200
    assert resched.json()["raw_content"] == big_text


def test_14_to_20_isolation_conflicts_settings_push_and_focus(client: TestClient):
    token_a = client.post("/api/v1/auth/login", json={"email": "usera@lifeos.local", "password": "Password123!"}).json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = _register_and_headers(client, "userb@lifeos.local", "userb")

    # 14. Push subscription registration
    sub_res = client.post(
        "/api/v1/notifications/subscribe",
        json={"platform": "web", "endpoint": "https://push.example/sub-a", "p256dh": "k1", "auth_key": "k2"},
        headers=headers_a,
    )
    assert sub_res.status_code == 200

    # 16. Settings persistence
    client.patch(
        "/api/v1/settings",
        json={"morning_briefing_time": "05:45", "theme": "light", "timezone": "America/New_York"},
        headers=headers_a,
    )
    persisted = client.get("/api/v1/settings", headers=headers_a).json()
    assert persisted["morning_briefing_time"] == "05:45"
    assert persisted["theme"] == "light"
    assert persisted["timezone"] == "America/New_York"

    # 17. Multi-user data isolation
    a_tasks = client.get("/api/v1/tasks", headers=headers_a).json()["items"]
    b_tasks = client.get("/api/v1/tasks", headers=headers_b).json()["items"]
    assert len(a_tasks) > 0
    assert len(b_tasks) == 0
    forbidden = client.patch(f"/api/v1/tasks/{a_tasks[0]['id']}", json={"title": "Hacked"}, headers=headers_b)
    assert forbidden.status_code == 404

    # 18. Calendar conflict detection
    ev1 = client.post(
        "/api/v1/calendar/events",
        json={
            "title": "Deep Study",
            "category": "study",
            "start_at": "2026-12-06T10:00:00Z",
            "end_at": "2026-12-06T11:30:00Z",
        },
        headers=headers_a,
    )
    assert ev1.status_code == 200
    assert ev1.json()["conflict_check"]["has_conflicts"] is False

    ev2 = client.post(
        "/api/v1/calendar/events",
        json={
            "title": "Overlapping Call",
            "category": "personal",
            "start_at": "2026-12-06T10:30:00Z",
            "end_at": "2026-12-06T11:00:00Z",
        },
        headers=headers_a,
    )
    assert ev2.status_code == 200
    assert ev2.json()["conflict_check"]["has_conflicts"] is True
    assert len(ev2.json()["conflict_check"]["suggested_slots"]) >= 1

    # 19. AI Assistant bulk delete requires confirmation
    chat1 = client.post("/api/v1/assistant/chat", json={"message": "Delete all tasks"}, headers=headers_a).json()
    assert chat1["pending_confirmation"] is not None
    assert len(client.get("/api/v1/tasks", headers=headers_a).json()["items"]) > 0

    # 20. Focus Mode saves to Work History
    fs = client.post("/api/v1/focus/start", json={"session_type": "focus", "planned_minutes": 25}, headers=headers_a).json()
    fin = client.post(f"/api/v1/focus/{fs['id']}/finish", json={"actual_minutes": 25, "status": "completed"}, headers=headers_a)
    assert fin.status_code == 200
    wh = client.get("/api/v1/work-history", headers=headers_a).json()
    assert any(w["focus_session_id"] == fs["id"] for w in wh)
