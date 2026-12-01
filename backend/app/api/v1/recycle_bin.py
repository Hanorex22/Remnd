"""Unified Recycle Bin, Bulk Delete, Restore, and Permanent Deletion endpoints."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.life import CalendarEvent, Goal, Habit
from app.models.reminders import Reminder, ReminderSchedule
from app.models.study import StudyPlan, StudySubject, StudyTopic
from app.models.tasks import Note, Task, TaskList, WorkHistory
from app.models.user import User
from app.services.reminder_engine import cancel_task_reminders, sync_reminder_schedule

router = APIRouter(prefix="/recycle-bin", tags=["Recycle Bin & Bulk Actions"])


class RecycleItemRef(BaseModel):
    id: str
    item_type: str
    # study_plan | study_subject | study_topic | task | task_list | reminder | calendar_event | habit | goal | note


class BulkItemsRequest(BaseModel):
    items: List[RecycleItemRef] = Field(default_factory=list)
    delete_history: bool = False


def _cancel_study_topic_dependents(db: Session, topic_ids: List[str], user_id: str, now: datetime) -> None:
    if not topic_ids:
        return
    # Cancel future reminders linked to these study topics
    rems = (
        db.query(Reminder)
        .filter(
            Reminder.user_id == user_id,
            Reminder.study_topic_id.in_(topic_ids),
            Reminder.deleted_at.is_(None),
        )
        .all()
    )
    for r in rems:
        r.is_active = False
        r.is_completed = True
        r.next_trigger_at = None
        db.query(ReminderSchedule).filter(
            ReminderSchedule.reminder_id == r.id, ReminderSchedule.status == "pending"
        ).update({"status": "cancelled"})

    # Soft-delete future calendar events linked to these study topics
    db.query(CalendarEvent).filter(
        CalendarEvent.user_id == user_id,
        CalendarEvent.study_topic_id.in_(topic_ids),
        CalendarEvent.deleted_at.is_(None),
        CalendarEvent.start_at >= now,
    ).update({"deleted_at": now}, synchronize_session=False)


def _soft_delete_one(db: Session, user_id: str, item_type: str, item_id: str, now: datetime, delete_history: bool = False) -> Optional[str]:
    if item_type == "task":
        obj = db.query(Task).filter(Task.id == item_id, Task.user_id == user_id, Task.deleted_at.is_(None)).first()
        if not obj:
            return None
        obj.deleted_at = now
        cancel_task_reminders(db, obj.id, user_id)
        db.query(CalendarEvent).filter(
            CalendarEvent.user_id == user_id,
            CalendarEvent.task_id == obj.id,
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start_at >= now,
        ).update({"deleted_at": now}, synchronize_session=False)
        return obj.title

    if item_type == "task_list":
        obj = db.query(TaskList).filter(TaskList.id == item_id, TaskList.user_id == user_id, TaskList.deleted_at.is_(None)).first()
        if not obj:
            return None
        obj.deleted_at = now
        return obj.name

    if item_type == "reminder":
        obj = db.query(Reminder).filter(Reminder.id == item_id, Reminder.user_id == user_id, Reminder.deleted_at.is_(None)).first()
        if not obj:
            return None
        obj.deleted_at = now
        obj.is_active = False
        obj.next_trigger_at = None
        db.query(ReminderSchedule).filter(
            ReminderSchedule.reminder_id == obj.id, ReminderSchedule.status == "pending"
        ).update({"status": "cancelled"})
        return obj.title

    if item_type == "study_plan":
        plan = db.query(StudyPlan).filter(StudyPlan.id == item_id, StudyPlan.user_id == user_id, StudyPlan.deleted_at.is_(None)).first()
        if not plan:
            return None
        plan.deleted_at = now
        db.query(StudySubject).filter(StudySubject.study_plan_id == plan.id, StudySubject.user_id == user_id, StudySubject.deleted_at.is_(None)).update(
            {"deleted_at": now}, synchronize_session=False
        )
        topics = db.query(StudyTopic).filter(StudyTopic.study_plan_id == plan.id, StudyTopic.user_id == user_id, StudyTopic.deleted_at.is_(None)).all()
        topic_ids = [t.id for t in topics]
        for t in topics:
            t.deleted_at = now
        _cancel_study_topic_dependents(db, topic_ids, user_id, now)
        if delete_history and topic_ids:
            db.query(WorkHistory).filter(WorkHistory.user_id == user_id, WorkHistory.study_topic_id.in_(topic_ids)).delete(synchronize_session=False)
        return plan.title

    if item_type == "study_subject":
        subj = db.query(StudySubject).filter(StudySubject.id == item_id, StudySubject.user_id == user_id, StudySubject.deleted_at.is_(None)).first()
        if not subj:
            return None
        subj.deleted_at = now
        topics = db.query(StudyTopic).filter(StudyTopic.subject_id == subj.id, StudyTopic.user_id == user_id, StudyTopic.deleted_at.is_(None)).all()
        topic_ids = [t.id for t in topics]
        for t in topics:
            t.deleted_at = now
        _cancel_study_topic_dependents(db, topic_ids, user_id, now)
        return subj.name

    if item_type == "study_topic":
        topic = db.query(StudyTopic).filter(StudyTopic.id == item_id, StudyTopic.user_id == user_id, StudyTopic.deleted_at.is_(None)).first()
        if not topic:
            return None
        topic.deleted_at = now
        _cancel_study_topic_dependents(db, [topic.id], user_id, now)
        return topic.title

    if item_type == "calendar_event":
        ev = db.query(CalendarEvent).filter(CalendarEvent.id == item_id, CalendarEvent.user_id == user_id, CalendarEvent.deleted_at.is_(None)).first()
        if not ev:
            return None
        ev.deleted_at = now
        return ev.title

    if item_type == "habit":
        h = db.query(Habit).filter(Habit.id == item_id, Habit.user_id == user_id, Habit.deleted_at.is_(None)).first()
        if not h:
            return None
        h.deleted_at = now
        h.is_active = False
        return h.title

    if item_type == "goal":
        g = db.query(Goal).filter(Goal.id == item_id, Goal.user_id == user_id, Goal.deleted_at.is_(None)).first()
        if not g:
            return None
        g.deleted_at = now
        return g.title

    if item_type == "note":
        n = db.query(Note).filter(Note.id == item_id, Note.user_id == user_id, Note.deleted_at.is_(None)).first()
        if not n:
            return None
        n.deleted_at = now
        return n.title

    return None


def _restore_one(db: Session, user_id: str, item_type: str, item_id: str) -> bool:
    if item_type == "task":
        obj = db.query(Task).filter(Task.id == item_id, Task.user_id == user_id, Task.deleted_at.isnot(None)).first()
        if not obj:
            return False
        obj.deleted_at = None
        return True

    if item_type == "task_list":
        obj = db.query(TaskList).filter(TaskList.id == item_id, TaskList.user_id == user_id, TaskList.deleted_at.isnot(None)).first()
        if not obj:
            return False
        obj.deleted_at = None
        return True

    if item_type == "reminder":
        obj = db.query(Reminder).filter(Reminder.id == item_id, Reminder.user_id == user_id, Reminder.deleted_at.isnot(None)).first()
        if not obj:
            return False
        obj.deleted_at = None
        if not obj.is_completed:
            obj.is_active = True
            sync_reminder_schedule(db, obj)
        return True

    if item_type == "study_plan":
        plan = db.query(StudyPlan).filter(StudyPlan.id == item_id, StudyPlan.user_id == user_id, StudyPlan.deleted_at.isnot(None)).first()
        if not plan:
            return False
        plan.deleted_at = None
        db.query(StudySubject).filter(StudySubject.study_plan_id == plan.id, StudySubject.user_id == user_id).update(
            {"deleted_at": None}, synchronize_session=False
        )
        db.query(StudyTopic).filter(StudyTopic.study_plan_id == plan.id, StudyTopic.user_id == user_id).update(
            {"deleted_at": None}, synchronize_session=False
        )
        return True

    if item_type == "study_subject":
        subj = db.query(StudySubject).filter(StudySubject.id == item_id, StudySubject.user_id == user_id, StudySubject.deleted_at.isnot(None)).first()
        if not subj:
            return False
        subj.deleted_at = None
        db.query(StudyTopic).filter(StudyTopic.subject_id == subj.id, StudyTopic.user_id == user_id).update(
            {"deleted_at": None}, synchronize_session=False
        )
        return True

    if item_type == "study_topic":
        topic = db.query(StudyTopic).filter(StudyTopic.id == item_id, StudyTopic.user_id == user_id, StudyTopic.deleted_at.isnot(None)).first()
        if not topic:
            return False
        topic.deleted_at = None
        return True

    if item_type == "calendar_event":
        ev = db.query(CalendarEvent).filter(CalendarEvent.id == item_id, CalendarEvent.user_id == user_id, CalendarEvent.deleted_at.isnot(None)).first()
        if not ev:
            return False
        ev.deleted_at = None
        return True

    if item_type == "habit":
        h = db.query(Habit).filter(Habit.id == item_id, Habit.user_id == user_id, Habit.deleted_at.isnot(None)).first()
        if not h:
            return False
        h.deleted_at = None
        h.is_active = True
        return True

    if item_type == "goal":
        g = db.query(Goal).filter(Goal.id == item_id, Goal.user_id == user_id, Goal.deleted_at.isnot(None)).first()
        if not g:
            return False
        g.deleted_at = None
        return True

    if item_type == "note":
        n = db.query(Note).filter(Note.id == item_id, Note.user_id == user_id, Note.deleted_at.isnot(None)).first()
        if not n:
            return False
        n.deleted_at = None
        return True

    return False


def _permanent_delete_one(db: Session, user_id: str, item_type: str, item_id: str) -> bool:
    model_map = {
        "task": Task,
        "task_list": TaskList,
        "reminder": Reminder,
        "study_plan": StudyPlan,
        "study_subject": StudySubject,
        "study_topic": StudyTopic,
        "calendar_event": CalendarEvent,
        "habit": Habit,
        "goal": Goal,
        "note": Note,
    }
    model = model_map.get(item_type)
    if not model:
        return False
    obj = db.query(model).filter(model.id == item_id, model.user_id == user_id).first()
    if not obj:
        return False
    db.delete(obj)
    return True


@router.get("")
def list_recycle_bin(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """List all soft-deleted items with 30-day retention metadata."""
    items = []

    def _add(rows, item_type: str, name_attr: str, category: str):
        for r in rows:
            d_at = r.deleted_at
            if d_at and d_at.tzinfo is None:
                d_at = d_at.replace(tzinfo=timezone.utc)
            items.append(
                {
                    "id": r.id,
                    "item_type": item_type,
                    "name": getattr(r, name_attr),
                    "category": category,
                    "deleted_at": d_at.isoformat() if d_at else None,
                    "expires_at": (d_at + timedelta(days=30)).isoformat() if d_at else None,
                }
            )

    _add(db.query(StudyPlan).filter(StudyPlan.user_id == current_user.id, StudyPlan.deleted_at.isnot(None)).all(), "study_plan", "title", "Study Planner")
    _add(db.query(StudySubject).filter(StudySubject.user_id == current_user.id, StudySubject.deleted_at.isnot(None)).all(), "study_subject", "name", "Study Subject")
    _add(db.query(StudyTopic).filter(StudyTopic.user_id == current_user.id, StudyTopic.deleted_at.isnot(None)).all(), "study_topic", "title", "Study Topic")
    _add(db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.isnot(None)).all(), "task", "title", "To-Do Task")
    _add(db.query(TaskList).filter(TaskList.user_id == current_user.id, TaskList.deleted_at.isnot(None)).all(), "task_list", "name", "Task List")
    _add(db.query(Reminder).filter(Reminder.user_id == current_user.id, Reminder.deleted_at.isnot(None)).all(), "reminder", "title", "Reminder")
    _add(db.query(CalendarEvent).filter(CalendarEvent.user_id == current_user.id, CalendarEvent.deleted_at.isnot(None)).all(), "calendar_event", "title", "Calendar Event")
    _add(db.query(Habit).filter(Habit.user_id == current_user.id, Habit.deleted_at.isnot(None)).all(), "habit", "title", "Habit")
    _add(db.query(Goal).filter(Goal.user_id == current_user.id, Goal.deleted_at.isnot(None)).all(), "goal", "title", "Goal")
    _add(db.query(Note).filter(Note.user_id == current_user.id, Note.deleted_at.isnot(None)).all(), "note", "title", "Note")

    items.sort(key=lambda x: x["deleted_at"] or "", reverse=True)
    return {"retention_days": 30, "items": items}


@router.post("/bulk-delete")
def bulk_soft_delete(
    payload: BulkItemsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    deleted_names = []
    for ref in payload.items:
        name = _soft_delete_one(db, current_user.id, ref.item_type, ref.id, now, delete_history=payload.delete_history)
        if name is not None:
            deleted_names.append({"id": ref.id, "item_type": ref.item_type, "name": name})
    current_user.sync_version += 1
    db.commit()
    return {"deleted_count": len(deleted_names), "deleted": deleted_names}


@router.post("/restore")
def restore_items(
    payload: BulkItemsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    restored = 0
    for ref in payload.items:
        if _restore_one(db, current_user.id, ref.item_type, ref.id):
            restored += 1
    current_user.sync_version += 1
    db.commit()
    return {"restored_count": restored}


@router.delete("/permanent")
def permanent_delete_items(
    payload: BulkItemsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deleted = 0
    for ref in payload.items:
        if _permanent_delete_one(db, current_user.id, ref.item_type, ref.id):
            deleted += 1
    current_user.sync_version += 1
    db.commit()
    return {"permanently_deleted_count": deleted}


@router.delete("/empty")
def empty_recycle_bin(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    total = 0
    for model in [StudyTopic, StudySubject, StudyPlan, Task, TaskList, Reminder, CalendarEvent, Habit, Goal, Note]:
        rows = db.query(model).filter(model.user_id == current_user.id, model.deleted_at.isnot(None)).all()
        for r in rows:
            db.delete(r)
            total += 1
    current_user.sync_version += 1
    db.commit()
    return {"purged_count": total}
