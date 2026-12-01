"""Smart Reminder Engine API, push subscriptions, and Notification Center logs."""

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.reminders import NotificationLog, Reminder, ReminderSchedule
from app.models.tasks import Task
from app.models.user import PushSubscription, User, UserSettings
from app.schemas.auth import PushSubscriptionCreate
from app.schemas.reminders import (
    NotificationLogOut,
    ReminderActionRequest,
    ReminderCreate,
    ReminderOut,
    ReminderUpdate,
)
from app.services.reminder_engine import (
    cancel_task_reminders,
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
    limit: int = 50,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(NotificationLog).filter(NotificationLog.user_id == current_user.id)
    if unread_only:
        q = q.filter(NotificationLog.is_read == False)  # noqa: E712
    return q.order_by(NotificationLog.created_at.desc()).limit(min(200, limit)).all()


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
