"""Smart Reminder scheduling engine, timezone/DST calculator, and push dispatcher."""

import json
import logging
from datetime import datetime, time, timedelta, timezone
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo

from dateutil.relativedelta import relativedelta
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.reminders import NotificationLog, Reminder, ReminderSchedule
from app.models.tasks import Task
from app.models.user import PushSubscription, UserSettings

logger = logging.getLogger("lifeos.reminders")
settings = get_settings()


def _parse_hhmm(hhmm: str) -> time:
    parts = (hhmm or "09:00").strip().split(":")
    hour = max(0, min(23, int(parts[0])))
    minute = max(0, min(59, int(parts[1]) if len(parts) > 1 else 0))
    return time(hour=hour, minute=minute)


def _get_zone(tz_name: str) -> ZoneInfo:
    try:
        return ZoneInfo(tz_name or "UTC")
    except Exception:
        return ZoneInfo("UTC")


def is_in_quiet_hours(dt_utc: datetime, user_settings: Optional[UserSettings]) -> bool:
    if not user_settings or not user_settings.quiet_hours_enabled:
        return False
    tz = _get_zone(user_settings.timezone)
    local_t = dt_utc.astimezone(tz).time()
    q_start = _parse_hhmm(user_settings.quiet_hours_start)
    q_end = _parse_hhmm(user_settings.quiet_hours_end)
    if q_start <= q_end:
        return q_start <= local_t < q_end
    # Overnight quiet hours e.g. 23:00 -> 05:30
    return local_t >= q_start or local_t < q_end


def compute_initial_trigger(reminder: Reminder) -> Optional[datetime]:
    """Compute the initial UTC trigger datetime in the reminder's timezone."""
    tz = _get_zone(reminder.timezone)
    try:
        d = datetime.strptime(reminder.reminder_date, "%Y-%m-%d").date()
    except ValueError:
        d = datetime.now(tz).date()

    effective_time_str = reminder.start_time or reminder.exact_time
    t = _parse_hhmm(effective_time_str)
    local_dt = datetime.combine(d, t, tzinfo=tz)

    # If weekdays filter is set and initial date isn't in repeat_weekdays, advance to matching weekday
    if reminder.repeat_interval_type == "weekdays" and reminder.repeat_weekdays:
        allowed = set(int(x) for x in reminder.repeat_weekdays)
        for _ in range(7):
            if local_dt.weekday() in allowed:
                break
            local_dt += timedelta(days=1)

    return local_dt.astimezone(timezone.utc)


def _within_time_window(local_dt: datetime, reminder: Reminder) -> bool:
    if reminder.start_time:
        st = _parse_hhmm(reminder.start_time)
        if local_dt.time() < st:
            return False
    if reminder.end_time:
        et = _parse_hhmm(reminder.end_time)
        # Stop when end time is reached (exclusive of end_time e.g. 9:00..11:30 stops at 12:00)
        if local_dt.time() >= et:
            return False
    return True


def compute_next_trigger(reminder: Reminder, from_utc: datetime) -> Optional[datetime]:
    """Calculate the next recurrence trigger after `from_utc`, honoring end_time and frequency limits."""
    if not reminder.is_active or reminder.is_completed or not reminder.auto_repeat:
        return None
    if reminder.repeat_frequency_limit and reminder.trigger_count >= reminder.repeat_frequency_limit:
        return None

    rtype = (reminder.repeat_interval_type or "none").lower()
    val = max(1, int(reminder.repeat_interval_value or 1))
    tz = _get_zone(reminder.timezone)
    local_cur = from_utc.astimezone(tz)

    if rtype == "none":
        return None
    elif rtype == "minutes":
        local_next = local_cur + timedelta(minutes=val)
    elif rtype == "hours":
        local_next = local_cur + timedelta(hours=val)
    elif rtype == "daily":
        local_next = local_cur + timedelta(days=val)
    elif rtype == "weekly":
        local_next = local_cur + timedelta(weeks=val)
    elif rtype == "monthly":
        local_next = local_cur + relativedelta(months=val)
    elif rtype == "weekdays":
        allowed = set(int(x) for x in (reminder.repeat_weekdays or []))
        if not allowed:
            return None
        local_next = local_cur + timedelta(days=1)
        for _ in range(7):
            if local_next.weekday() in allowed:
                break
            local_next += timedelta(days=1)
    elif rtype == "custom":
        # Custom defaults to interval minutes if > 0
        local_next = local_cur + timedelta(minutes=max(1, reminder.repeat_interval_value or 30))
    else:
        return None

    # Enforce same-day end_time cutoff for intra-day intervals (minutes/hours/custom)
    if rtype in {"minutes", "hours", "custom"} and reminder.end_time:
        if not _within_time_window(local_next, reminder):
            return None

    return local_next.astimezone(timezone.utc)


def preview_occurrences(reminder: Reminder, limit: int = 20) -> List[str]:
    """Generate an ISO timestamp preview of upcoming reminder occurrences (used by UI & tests)."""
    first = compute_initial_trigger(reminder)
    if not first:
        return []
    results = []
    cur = first
    sim_count = 0
    while cur and len(results) < limit:
        results.append(cur.astimezone(_get_zone(reminder.timezone)).isoformat())
        sim_count += 1
        if reminder.repeat_frequency_limit and sim_count >= reminder.repeat_frequency_limit:
            break
        # Temporarily evaluate next without mutating DB state
        rtype = (reminder.repeat_interval_type or "none").lower()
        if rtype == "none" or not reminder.auto_repeat:
            break
        nxt = compute_next_trigger(reminder, cur)
        if not nxt or nxt <= cur:
            break
        cur = nxt
    return results


def sync_reminder_schedule(db: Session, reminder: Reminder) -> None:
    """Create or refresh the next pending ReminderSchedule row idempotently."""
    # Cancel old pending schedules when re-syncing
    db.query(ReminderSchedule).filter(
        ReminderSchedule.reminder_id == reminder.id,
        ReminderSchedule.status == "pending",
    ).update({"status": "cancelled"})

    if not reminder.is_active or reminder.is_completed or reminder.deleted_at is not None:
        reminder.next_trigger_at = None
        return

    target = reminder.snoozed_until or reminder.next_trigger_at or compute_initial_trigger(reminder)
    if not target:
        return

    reminder.next_trigger_at = target
    idem_key = f"{reminder.id}:{int(target.timestamp())}"
    existing = (
        db.query(ReminderSchedule)
        .filter(ReminderSchedule.reminder_id == reminder.id, ReminderSchedule.idempotency_key == idem_key)
        .first()
    )
    if not existing:
        sched = ReminderSchedule(
            reminder_id=reminder.id,
            user_id=reminder.user_id,
            scheduled_for=target,
            idempotency_key=idem_key,
            status="pending",
        )
        db.add(sched)
    else:
        existing.status = "pending"
        existing.scheduled_for = target


def cancel_task_reminders(db: Session, task_id: str, user_id: str) -> int:
    """Stop all future notifications for a task when completed or deleted."""
    now = datetime.now(timezone.utc)
    reminders = (
        db.query(Reminder)
        .filter(Reminder.task_id == task_id, Reminder.user_id == user_id, Reminder.is_completed == False)  # noqa: E712
        .all()
    )
    count = 0
    for rem in reminders:
        rem.is_completed = True
        rem.is_active = False
        rem.next_trigger_at = None
        rem.snoozed_until = None
        db.query(ReminderSchedule).filter(
            ReminderSchedule.reminder_id == rem.id,
            ReminderSchedule.status == "pending",
        ).update({"status": "cancelled"})
        count += 1
    if count:
        db.flush()
    return count


def _send_web_push(sub: PushSubscription, title: str, body: str, data: dict) -> Tuple[bool, Optional[str]]:
    if not settings.VAPID_PRIVATE_KEY or not sub.p256dh or not sub.auth_key:
        return False, "VAPID keys or subscription keys not configured"
    try:
        from pywebpush import webpush

        payload = json.dumps({"title": title, "body": body, "data": data})
        webpush(
            subscription_info={
                "endpoint": sub.endpoint,
                "keys": {"p256dh": sub.p256dh, "auth": sub.auth_key},
            },
            data=payload,
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_CLAIM_EMAIL},
        )
        return True, None
    except Exception as exc:
        return False, str(exc)


def _send_fcm(sub: PushSubscription, title: str, body: str, data: dict) -> Tuple[bool, Optional[str]]:
    if not settings.FIREBASE_CREDENTIALS_PATH or not sub.fcm_token:
        return False, "FCM credentials or device token not configured"
    try:
        import firebase_admin
        from firebase_admin import credentials, messaging

        if not firebase_admin._apps:
            cred = credentials.Certificate(settings.FIREBASE_CREDENTIALS_PATH)
            firebase_admin.initialize_app(cred)

        msg = messaging.Message(
            notification=messaging.Notification(title=title, body=body),
            data={k: str(v) for k, v in data.items()},
            token=sub.fcm_token,
        )
        messaging.send(msg)
        return True, None
    except Exception as exc:
        return False, str(exc)


def dispatch_notification(
    db: Session,
    user_id: str,
    title: str,
    body: str,
    channel: str = "in_app",
    reminder: Optional[Reminder] = None,
    task_id: Optional[str] = None,
    extra_payload: Optional[dict] = None,
    dedup_key: Optional[str] = None,
) -> NotificationLog:
    """Create a lightweight notification log idempotently and attempt Web Push / FCM delivery."""
    if dedup_key:
        existing_log = (
            db.query(NotificationLog)
            .filter(NotificationLog.user_id == user_id, NotificationLog.dedup_key == dedup_key)
            .first()
        )
        if existing_log:
            return existing_log

    now = datetime.now(timezone.utc)
    # Determine contextual notification_type and route from reminder/channel
    notif_type = channel
    route = "tasks"
    if reminder:
        if reminder.study_topic_id:
            notif_type = "study_reminder"
            route = "study"
        elif reminder.note_id:
            notif_type = "note_reminder"
            route = "notepad"
        elif reminder.habit_id:
            notif_type = "habit_reminder"
            route = "habits"
        elif reminder.task_id:
            notif_type = "task_reminder"
            route = "tasks"
        else:
            notif_type = "reminder"
            route = "reminders"
    elif channel == "morning_briefing":
        route = "my-day"
    elif channel == "evening_review":
        route = "my-day"
    elif channel == "daily_intention":
        route = "my-day"

    default_actions = (
        ["open", "dismiss"]
        if channel in {"morning_briefing", "evening_review", "daily_intention"}
        else ["complete", "snooze", "open", "dismiss"]
    )
    payload = {
        "notification_type": notif_type,
        "route": route,
        "reminder_id": reminder.id if reminder else None,
        "task_id": task_id or (reminder.task_id if reminder else None),
        "study_topic_id": reminder.study_topic_id if reminder else None,
        "note_id": reminder.note_id if reminder else None,
        "habit_id": reminder.habit_id if reminder else None,
        "sound": reminder.notification_sound if reminder else "chime",
        "priority": reminder.priority if reminder else "medium",
        "actions": default_actions,
        **(extra_payload or {}),
    }

    in_app_log = NotificationLog(
        user_id=user_id,
        reminder_id=reminder.id if reminder else None,
        task_id=payload["task_id"],
        channel=channel,
        title=title[:250],
        body=body[:500],
        payload=payload,
        status="delivered",
        is_read=False,
        dedup_key=dedup_key,
        delivered_at=now,
    )
    db.add(in_app_log)

    subs = (
        db.query(PushSubscription)
        .filter(PushSubscription.user_id == user_id, PushSubscription.is_active == True)  # noqa: E712
        .all()
    )
    for sub in subs:
        if sub.platform == "web" and settings.VAPID_PRIVATE_KEY:
            ok, err = _send_web_push(sub, title, body, payload)
            db.add(
                NotificationLog(
                    user_id=user_id,
                    reminder_id=reminder.id if reminder else None,
                    task_id=payload["task_id"],
                    channel="web_push",
                    title=title,
                    body=body,
                    payload=payload,
                    status="delivered" if ok else "failed",
                    error_message=err,
                    is_read=True,
                    delivered_at=now if ok else None,
                )
            )
        elif sub.platform == "android_fcm" and settings.FIREBASE_CREDENTIALS_PATH:
            ok, err = _send_fcm(sub, title, body, payload)
            db.add(
                NotificationLog(
                    user_id=user_id,
                    reminder_id=reminder.id if reminder else None,
                    task_id=payload["task_id"],
                    channel="fcm",
                    title=title,
                    body=body,
                    payload=payload,
                    status="delivered" if ok else "failed",
                    error_message=err,
                    is_read=True,
                    delivered_at=now if ok else None,
                )
            )

    db.flush()
    return in_app_log


def process_due_reminders(db: Session, now_utc: Optional[datetime] = None) -> int:
    """Process all due reminder schedules safely and idempotently. Returns fired count."""
    now = now_utc or datetime.now(timezone.utc)
    fired = 0

    due_schedules = (
        db.query(ReminderSchedule)
        .filter(ReminderSchedule.status == "pending", ReminderSchedule.scheduled_for <= now)
        .order_by(ReminderSchedule.scheduled_for.asc())
        .all()
    )

    for sched in due_schedules:
        reminder = db.query(Reminder).filter(Reminder.id == sched.reminder_id).first()
        if not reminder or not reminder.is_active or reminder.is_completed or reminder.deleted_at is not None:
            sched.status = "cancelled"
            continue

        # Check linked task completion
        if reminder.task_id:
            task = db.query(Task).filter(Task.id == reminder.task_id).first()
            if task and (task.status == "completed" or task.deleted_at is not None):
                cancel_task_reminders(db, task.id, reminder.user_id)
                sched.status = "cancelled"
                continue

        user_settings = db.query(UserSettings).filter(UserSettings.user_id == reminder.user_id).first()
        if user_settings and not user_settings.notifications_enabled:
            sched.status = "cancelled"
            continue

        if is_in_quiet_hours(now, user_settings):
            sched.status = "skipped_quiet_hours"
            # Still advance next trigger so it doesn't loop forever
            nxt = compute_next_trigger(reminder, sched.scheduled_for)
            reminder.next_trigger_at = nxt
            if nxt:
                sync_reminder_schedule(db, reminder)
            continue

        dispatch_notification(
            db=db,
            user_id=reminder.user_id,
            title=reminder.title,
            body=reminder.description or f"Scheduled reminder ({reminder.exact_time})",
            channel="in_app",
            reminder=reminder,
            dedup_key=f"{reminder.user_id}:sched:{sched.idempotency_key}",
        )
        sched.status = "sent"
        sched.fired_at = now
        reminder.last_triggered_at = now
        reminder.snoozed_until = None
        reminder.trigger_count += 1

        nxt = compute_next_trigger(reminder, sched.scheduled_for)
        reminder.next_trigger_at = nxt
        if nxt:
            sync_reminder_schedule(db, reminder)
        else:
            # One-shot or reached end_time / frequency limit
            if reminder.repeat_interval_type == "none":
                reminder.is_active = False

        fired += 1

    db.commit()
    return fired


def cleanup_old_notifications(
    db: Session,
    user_id: Optional[str] = None,
    now_utc: Optional[datetime] = None,
) -> int:
    """
    Delete expired dismissed/read NotificationLog rows per user retention settings.
    NEVER deletes tasks, reminders, notes, study plans, or work history.
    """
    now = now_utc or datetime.now(timezone.utc)
    q = db.query(UserSettings)
    if user_id:
        q = q.filter(UserSettings.user_id == user_id)
    settings_rows = q.all()

    deleted_total = 0
    for uset in settings_rows:
        if user_id is None and not uset.notification_auto_cleanup_enabled:
            continue
        dismissed_cutoff = now - timedelta(days=max(1, uset.notification_dismissed_retention_days or 7))
        read_cutoff = now - timedelta(days=max(1, uset.notification_read_retention_days or 30))

        d1 = (
            db.query(NotificationLog)
            .filter(
                NotificationLog.user_id == uset.user_id,
                NotificationLog.status == "dismissed",
                NotificationLog.created_at < dismissed_cutoff,
            )
            .delete(synchronize_session=False)
        )
        d2 = (
            db.query(NotificationLog)
            .filter(
                NotificationLog.user_id == uset.user_id,
                NotificationLog.is_read == True,  # noqa: E712
                NotificationLog.status != "dismissed",
                NotificationLog.created_at < read_cutoff,
            )
            .delete(synchronize_session=False)
        )
        deleted_total += (d1 or 0) + (d2 or 0)

    db.commit()
    return deleted_total
