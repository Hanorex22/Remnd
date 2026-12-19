"""Smart Reminder Engine API, push subscriptions, and Notification Center logs."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.reminders import NotificationLog, Reminder, ReminderSchedule
from app.models.study import StudyTopic
from app.models.tasks import Task
from app.models.user import PushSubscription, User, UserSettings
from app.schemas.auth import PushSubscriptionCreate
from app.schemas.reminders import (
    NotificationLogActionRequest,
    NotificationLogOut,
    ReminderActionRequest,
    ReminderCreate,
    ReminderOut,
    ReminderUpdate,
)
from app.services.reminder_engine import (
    cancel_task_reminders,
    cleanup_old_notifications,
    compute_initial_trigger,
    preview_occurrences,
    process_due_reminders,
    sync_reminder_schedule,
)

router = APIRouter(tags=["Reminders & Notifications"])
settings = get_settings()


@router.get("/reminders", response_model=List[ReminderOut])
def list_reminders(
    active_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Reminder).filter(Reminder.user_id == current_user.id, Reminder.deleted_at.is_(None))
    if active_only:
        q = q.filter(Reminder.is_active == True, Reminder.is_completed == False)  # noqa: E712
    return q.order_by(Reminder.reminder_date.asc(), Reminder.exact_time.asc()).all()


@router.post("/reminders", response_model=ReminderOut, status_code=201)
def create_reminder(
    payload: ReminderCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    tz_name = payload.timezone or (uset.timezone if uset else "Asia/Kolkata")

    data = payload.model_dump()
    data["timezone"] = tz_name
    rem = Reminder(user_id=current_user.id, **data)
    rem.next_trigger_at = compute_initial_trigger(rem)
    db.add(rem)
    db.flush()
    sync_reminder_schedule(db, rem)
    db.commit()
    db.refresh(rem)
    return rem


@router.get("/reminders/{reminder_id}/preview")
def get_reminder_preview(
    reminder_id: str,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = db.query(Reminder).filter(Reminder.id == reminder_id, Reminder.user_id == current_user.id).first()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    return {"reminder_id": rem.id, "occurrences": preview_occurrences(rem, limit=min(50, limit))}


@router.patch("/reminders/{reminder_id}", response_model=ReminderOut)
def update_reminder(
    reminder_id: str,
    payload: ReminderUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = db.query(Reminder).filter(Reminder.id == reminder_id, Reminder.user_id == current_user.id, Reminder.deleted_at.is_(None)).first()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(rem, k, v)
    rem.next_trigger_at = compute_initial_trigger(rem)
    sync_reminder_schedule(db, rem)
    db.commit()
    db.refresh(rem)
    return rem


@router.post("/reminders/{reminder_id}/action", response_model=ReminderOut)
def reminder_action(
    reminder_id: str,
    payload: ReminderActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = db.query(Reminder).filter(Reminder.id == reminder_id, Reminder.user_id == current_user.id).first()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")

    now = datetime.now(timezone.utc)
    action = payload.action.lower()

    if action == "complete":
        rem.is_completed = True
        rem.is_active = False
        rem.next_trigger_at = None
        rem.snoozed_until = None
        db.query(ReminderSchedule).filter(
            ReminderSchedule.reminder_id == rem.id, ReminderSchedule.status == "pending"
        ).update({"status": "cancelled"})
        if rem.task_id:
            task = db.query(Task).filter(Task.id == rem.task_id, Task.user_id == current_user.id).first()
            if task and task.status != "completed":
                from app.api.v1.tasks import _record_task_completion_history

                task.status = "completed"
                task.completed_at = now
                _record_task_completion_history(db, task, current_user.id, "Completed from reminder action")
                cancel_task_reminders(db, task.id, current_user.id)
    elif action == "snooze":
        mins = payload.snooze_minutes or rem.snooze_duration_minutes or 10
        snooze_at = now + timedelta(minutes=mins)
        rem.snoozed_until = snooze_at
        rem.next_trigger_at = snooze_at
        rem.is_active = True
        sync_reminder_schedule(db, rem)
    elif action == "remind_again":
        again_at = now + timedelta(minutes=5)
        rem.snoozed_until = again_at
        rem.next_trigger_at = again_at
        rem.is_active = True
        sync_reminder_schedule(db, rem)
    elif action == "dismiss":
        rem.snoozed_until = None
    else:
        raise HTTPException(status_code=400, detail="Unsupported action")

    # Record action on latest notification log for this reminder
    latest_log = (
        db.query(NotificationLog)
        .filter(NotificationLog.reminder_id == rem.id, NotificationLog.user_id == current_user.id)
        .order_by(NotificationLog.created_at.desc())
        .first()
    )
    if latest_log:
        latest_log.action_taken = action
        latest_log.is_read = True

    db.commit()
    db.refresh(rem)
    return rem


@router.delete("/reminders/{reminder_id}")
def delete_reminder(
    reminder_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rem = db.query(Reminder).filter(Reminder.id == reminder_id, Reminder.user_id == current_user.id).first()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    rem.deleted_at = datetime.now(timezone.utc)
    rem.is_active = False
    db.query(ReminderSchedule).filter(
        ReminderSchedule.reminder_id == rem.id, ReminderSchedule.status == "pending"
    ).update({"status": "cancelled"})
    db.commit()
    return {"message": "Reminder deleted."}


@router.post("/reminders/process-due")
def trigger_due_processing(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Process due reminders immediately (also runs automatically in APScheduler background worker)."""
    fired = process_due_reminders(db)
    return {"fired": fired}


# --- Notifications & Push Subscriptions ---
@router.get("/notifications/vapid-key")
def get_vapid_public_key():
    return {"vapid_public_key": settings.VAPID_PUBLIC_KEY or ""}


@router.post("/notifications/subscribe")
def subscribe_push(
    payload: PushSubscriptionCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == current_user.id, PushSubscription.endpoint == payload.endpoint)
        .first()
    )
    if existing:
        existing.p256dh = payload.p256dh
        existing.auth_key = payload.auth_key
        existing.fcm_token = payload.fcm_token
        existing.platform = payload.platform
        existing.device_label = payload.device_label
        existing.is_active = True
    else:
        db.add(PushSubscription(user_id=current_user.id, **payload.model_dump()))
    db.commit()
    return {"message": "Push subscription saved."}


@router.get("/notifications/logs", response_model=List[NotificationLogOut])
def get_notification_logs(
    unread_only: bool = False,
    status_filter: str = "active",  # active | history | dismissed | acknowledged | all
    channel: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = 50,
    offset: int = 0,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(NotificationLog).filter(NotificationLog.user_id == current_user.id)
    if status_filter == "active":
        q = q.filter(NotificationLog.status != "dismissed")
    elif status_filter == "history":
        q = q.filter(
            or_(
                NotificationLog.status.in_(["dismissed", "acknowledged", "acted", "snoozed"]),
                NotificationLog.is_read == True,  # noqa: E712
            )
        )
    elif status_filter in {"dismissed", "acknowledged", "acted", "snoozed", "delivered"}:
        q = q.filter(NotificationLog.status == status_filter)

    if unread_only:
        q = q.filter(NotificationLog.is_read == False)  # noqa: E712
    if channel:
        q = q.filter(NotificationLog.channel == channel)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(or_(NotificationLog.title.ilike(pat), NotificationLog.body.ilike(pat)))
    return q.order_by(NotificationLog.created_at.desc()).offset(max(0, offset)).limit(min(200, limit)).all()


@router.post("/notifications/logs/{log_id}/action")
def act_on_notification(
    log_id: str,
    payload: NotificationLogActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Execute contextual Notification Center action: open | dismiss | acknowledge | done | snooze."""
    log = db.query(NotificationLog).filter(NotificationLog.id == log_id, NotificationLog.user_id == current_user.id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Notification not found")

    now = datetime.now(timezone.utc)
    action = payload.action.lower().strip()
    meta = dict(log.payload or {})

    if action == "dismiss":
        log.status = "dismissed"
        log.action_taken = "dismiss"
        log.is_read = True
        log.dismissed_at = now
        # Trim unnecessary payload keys while keeping reference metadata
        log.payload = {
            k: meta[k]
            for k in ("notification_type", "route", "reminder_id", "task_id", "study_topic_id", "note_id", "habit_id")
            if k in meta and meta[k] is not None
        }
        # NOTE: Do NOT disable recurring Reminder on dismiss; only clear any active snooze.
        if log.reminder_id:
            rem = db.query(Reminder).filter(Reminder.id == log.reminder_id, Reminder.user_id == current_user.id).first()
            if rem:
                rem.snoozed_until = None
        db.commit()
        return {"id": log.id, "status": log.status, "action_taken": log.action_taken}

    if action == "acknowledge":
        if log.status != "acknowledged":
            log.status = "acknowledged"
            log.action_taken = "acknowledge"
            log.is_read = True
            log.acknowledged_at = now
        if log.channel == "morning_briefing":
            uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
            if uset:
                uset.morning_acknowledged_date = meta.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        db.commit()
        return {"id": log.id, "status": log.status, "action_taken": log.action_taken}

    if action in {"done", "complete"}:
        log.status = "acted"
        log.action_taken = "complete"
        log.is_read = True
        if log.reminder_id:
            rem = db.query(Reminder).filter(Reminder.id == log.reminder_id, Reminder.user_id == current_user.id).first()
            if rem:
                rem.is_completed = True
                rem.is_active = False
                rem.next_trigger_at = None
                rem.snoozed_until = None
                db.query(ReminderSchedule).filter(
                    ReminderSchedule.reminder_id == rem.id, ReminderSchedule.status == "pending"
                ).update({"status": "cancelled"})
                if rem.study_topic_id:
                    topic = db.query(StudyTopic).filter(StudyTopic.id == rem.study_topic_id, StudyTopic.user_id == current_user.id).first()
                    if topic:
                        topic.is_completed = True
        task_id = log.task_id or meta.get("task_id")
        if task_id:
            task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
            if task and task.status != "completed":
                from app.api.v1.tasks import _record_task_completion_history

                task.status = "completed"
                task.completed_at = now
                _record_task_completion_history(db, task, current_user.id, "Completed from notification")
                cancel_task_reminders(db, task.id, current_user.id)
        db.commit()
        return {"id": log.id, "status": log.status, "action_taken": log.action_taken}

    if action == "snooze":
        uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
        mins = payload.snooze_minutes or (uset.default_snooze_minutes if uset else 10)
        snooze_at = now + timedelta(minutes=mins)
        log.status = "snoozed"
        log.action_taken = "snooze"
        log.is_read = True
        if log.reminder_id:
            rem = db.query(Reminder).filter(Reminder.id == log.reminder_id, Reminder.user_id == current_user.id).first()
            if rem:
                rem.snoozed_until = snooze_at
                rem.next_trigger_at = snooze_at
                rem.is_active = True
                sync_reminder_schedule(db, rem)
        else:
            # One-off snooze reminder for standalone notifications
            snooze_rem = Reminder(
                user_id=current_user.id,
                task_id=log.task_id,
                title=f"Snoozed: {log.title}",
                description=log.body,
                reminder_date=snooze_at.strftime("%Y-%m-%d"),
                exact_time=snooze_at.strftime("%H:%M"),
                repeat_interval_type="none",
                auto_repeat=False,
                is_active=True,
                next_trigger_at=snooze_at,
                timezone=uset.timezone if uset else "UTC",
            )
            db.add(snooze_rem)
            db.flush()
            sync_reminder_schedule(db, snooze_rem)
        db.commit()
        return {"id": log.id, "status": log.status, "action_taken": log.action_taken, "snoozed_until": snooze_at}

    if action == "open":
        log.is_read = True
        if log.channel == "morning_briefing":
            uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
            if uset:
                uset.morning_opened_date = meta.get("date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
        db.commit()
        route = str(meta.get("route") or "tasks").lstrip("/")
        if route.startswith("my-day"):
            view = "my-day"
        else:
            view = route
        record_id = meta.get("note_id") or meta.get("study_topic_id") or meta.get("habit_id") or log.task_id or meta.get("task_id") or log.reminder_id
        return {"id": log.id, "view": view, "record_id": record_id, "tab": meta.get("tab")}

    raise HTTPException(status_code=400, detail="Unsupported notification action")


@router.post("/notifications/logs/dismiss-all")
def dismiss_all_notifications(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    count = (
        db.query(NotificationLog)
        .filter(NotificationLog.user_id == current_user.id, NotificationLog.status != "dismissed")
        .update({"status": "dismissed", "action_taken": "dismiss", "is_read": True, "dismissed_at": now}, synchronize_session=False)
    )
    db.commit()
    return {"dismissed_count": count}


@router.post("/notifications/cleanup")
def trigger_notification_cleanup(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    deleted = cleanup_old_notifications(db, user_id=current_user.id)
    return {"deleted_count": deleted}


@router.delete("/notifications/history")
def clear_notification_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Clear notification history ONLY (never deletes tasks, reminders, notes, or study plans)."""
    deleted = (
        db.query(NotificationLog)
        .filter(NotificationLog.user_id == current_user.id)
        .delete(synchronize_session=False)
    )
    db.commit()
    return {"deleted_count": deleted}


@router.post("/notifications/logs/{log_id}/read")
def mark_notification_read(
    log_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    log = db.query(NotificationLog).filter(NotificationLog.id == log_id, NotificationLog.user_id == current_user.id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Notification not found")
    log.is_read = True
    db.commit()
    return {"message": "Marked as read"}


@router.post("/notifications/logs/read-all")
def mark_all_notifications_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    db.query(NotificationLog).filter(NotificationLog.user_id == current_user.id, NotificationLog.is_read == False).update(  # noqa: E712
        {"is_read": True}
    )
    db.commit()
    return {"message": "All notifications marked as read"}
