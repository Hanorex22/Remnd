"""User settings, data backup/export, and restore endpoints."""

from datetime import datetime, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.life import CalendarEvent, Goal, Habit
from app.models.reminders import Reminder
from app.models.tasks import Note, Task, TaskCategory, TaskList, WorkHistory
from app.models.user import User, UserSettings
from app.schemas.auth import UserSettingsOut, UserSettingsUpdate

router = APIRouter(prefix="/settings", tags=["Settings & Backup"])


def _ensure_settings(db: Session, user_id: str) -> UserSettings:
    uset = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    if not uset:
        uset = UserSettings(user_id=user_id)
        db.add(uset)
        db.commit()
        db.refresh(uset)
    return uset


@router.get("", response_model=UserSettingsOut)
def get_settings_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _ensure_settings(db, current_user.id)


@router.patch("", response_model=UserSettingsOut)
def update_settings_endpoint(
    payload: UserSettingsUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = _ensure_settings(db, current_user.id)
    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(uset, field, val)
    current_user.sync_version += 1
    db.commit()
    db.refresh(uset)
    return uset


@router.get("/backup/export")
def export_full_backup(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Export all user data (settings, categories, lists, tasks, reminders, notes, habits, goals, work history)."""
    uset = _ensure_settings(db, current_user.id)
    categories = db.query(TaskCategory).filter(TaskCategory.user_id == current_user.id).all()
    lists = db.query(TaskList).filter(TaskList.user_id == current_user.id, TaskList.deleted_at.is_(None)).all()
    tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()
    reminders = db.query(Reminder).filter(Reminder.user_id == current_user.id, Reminder.deleted_at.is_(None)).all()
    notes = db.query(Note).filter(Note.user_id == current_user.id, Note.deleted_at.is_(None)).all()
    habits = db.query(Habit).filter(Habit.user_id == current_user.id, Habit.deleted_at.is_(None)).all()
    goals = db.query(Goal).filter(Goal.user_id == current_user.id, Goal.deleted_at.is_(None)).all()
    history = db.query(WorkHistory).filter(WorkHistory.user_id == current_user.id).all()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "app": "LifeOS",
        "version": "1.0",
        "settings": UserSettingsOut.model_validate(uset).model_dump(),
        "categories": [{"name": c.name, "color": c.color, "icon": c.icon} for c in categories],
        "lists": [{"name": l.name, "description": l.description, "color": l.color} for l in lists],
        "tasks": [
            {
                "title": t.title,
                "description": t.description,
                "notes": t.notes,
                "status": t.status,
                "priority": t.priority,
                "tags": t.tags,
                "estimated_minutes": t.estimated_minutes,
            }
            for t in tasks
        ],
        "reminders": [
            {
                "title": r.title,
                "description": r.description,
                "reminder_date": r.reminder_date,
                "exact_time": r.exact_time,
                "repeat_interval_type": r.repeat_interval_type,
                "repeat_interval_value": r.repeat_interval_value,
            }
            for r in reminders
        ],
        "notes": [{"title": n.title, "content": n.content, "tags": n.tags} for n in notes],
        "habits": [{"title": h.title, "frequency": h.frequency, "color": h.color} for h in habits],
        "goals": [{"title": g.title, "target_value": g.target_value, "current_value": g.current_value} for g in goals],
        "work_history_count": len(history),
    }


@router.post("/backup/restore")
def restore_backup(
    payload: Dict[str, Any],
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Restore tasks, lists, notes, and habits from an exported JSON backup safely."""
    restored = {"lists": 0, "tasks": 0, "notes": 0, "habits": 0}
    for lst in payload.get("lists", []):
        if lst.get("name"):
            db.add(TaskList(user_id=current_user.id, name=lst["name"], description=lst.get("description", ""), color=lst.get("color", "#6366f1")))
            restored["lists"] += 1
    for t in payload.get("tasks", []):
        if t.get("title"):
            db.add(
                Task(
                    user_id=current_user.id,
                    title=t["title"],
                    description=t.get("description", ""),
                    notes=t.get("notes", ""),
                    status=t.get("status", "not_started"),
                    priority=t.get("priority", "medium"),
                    tags=t.get("tags", []),
                    estimated_minutes=t.get("estimated_minutes", 30),
                )
            )
            restored["tasks"] += 1
    for n in payload.get("notes", []):
        if n.get("title"):
            db.add(Note(user_id=current_user.id, title=n["title"], content=n.get("content", ""), tags=n.get("tags", [])))
            restored["notes"] += 1
    for h in payload.get("habits", []):
        if h.get("title"):
            db.add(Habit(user_id=current_user.id, title=h["title"], frequency=h.get("frequency", "daily"), color=h.get("color", "#10b981")))
            restored["habits"] += 1
    db.commit()
    return {"message": "Backup restored successfully.", "restored": restored}
