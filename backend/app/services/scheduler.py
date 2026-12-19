"""Background APScheduler service for server-side reminders, Morning Briefings, and Evening Reviews."""

import logging
from datetime import datetime, time, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.life import DailyIntention, DailyReview
from app.models.reminders import NotificationLog
from app.models.user import User, UserSettings
from app.services.briefing_service import generate_evening_review_snapshot, generate_morning_briefing
from app.services.reminder_engine import (
    cleanup_old_notifications,
    dispatch_notification,
    is_in_quiet_hours,
    process_due_reminders,
)

logger = logging.getLogger("lifeos.scheduler")
settings = get_settings()

_scheduler: BackgroundScheduler | None = None


def _parse_hhmm(val: Optional[str], fallback: str) -> time:
    raw = (val or fallback).strip()
    parts = raw.split(":")
    h = max(0, min(23, int(parts[0])))
    m = max(0, min(59, int(parts[1]) if len(parts) > 1 else 0))
    return time(hour=h, minute=m)


def _compute_attempt_slots(
    today_date,
    tz: ZoneInfo,
    start_hhmm: str,
    repeat_enabled: bool,
    interval_minutes: int,
    max_attempts: int,
    end_hhmm: Optional[str],
) -> list[datetime]:
    start_t = _parse_hhmm(start_hhmm, "06:00")
    start_dt = datetime.combine(today_date, start_t, tzinfo=tz)
    end_dt: Optional[datetime] = None
    if end_hhmm:
        end_t = _parse_hhmm(end_hhmm, "23:59")
        end_dt = datetime.combine(today_date, end_t, tzinfo=tz)
        if end_dt < start_dt:
            end_dt += timedelta(days=1)

    attempts = max(1, int(max_attempts or 1)) if repeat_enabled else 1
    step = max(1, int(interval_minutes or 15))
    slots: list[datetime] = []
    for idx in range(attempts):
        slot = start_dt + timedelta(minutes=idx * step)
        if end_dt and slot > end_dt:
            break
        slots.append(slot)
    return slots


def _check_daily_briefings(now_utc: Optional[datetime] = None, db: Optional[Session] = None) -> int:
    """
    Dispatch Morning Briefing and Evening Review notifications (including configurable
    follow-up reminders until acknowledged / review completed). Returns notification count sent.
    """
    owns_db = db is None
    session = db or SessionLocal()
    sent_count = 0
    try:
        current_utc = now_utc or datetime.now(timezone.utc)
        users = session.query(User).filter(User.is_active == True).all()  # noqa: E712
        for user in users:
            uset = session.query(UserSettings).filter(UserSettings.user_id == user.id).first()
            if not uset or not uset.notifications_enabled:
                continue
            if is_in_quiet_hours(current_utc, uset):
                continue
            try:
                tz = ZoneInfo(uset.timezone or "UTC")
            except Exception:
                tz = ZoneInfo("UTC")

            local_now = current_utc.astimezone(tz)
            today_str = local_now.strftime("%Y-%m-%d")

            # --- 1. Morning Briefing & Follow-up Reminders ---
            if uset.morning_notification_enabled:
                already_acked = uset.morning_stop_on_ack and (uset.morning_acknowledged_date == today_str)
                if not already_acked:
                    first_time = uset.morning_first_reminder_time or uset.morning_briefing_time or "06:00"
                    slots = _compute_attempt_slots(
                        local_now.date(),
                        tz,
                        first_time,
                        uset.morning_repeat_enabled,
                        uset.morning_repeat_interval_minutes,
                        uset.morning_max_attempts,
                        uset.morning_end_time,
                    )
                    existing_logs = (
                        session.query(NotificationLog)
                        .filter(
                            NotificationLog.user_id == user.id,
                            NotificationLog.channel == "morning_briefing",
                            NotificationLog.title.contains(today_str),
                        )
                        .count()
                    )
                    due_slots = [s for s in slots if s <= local_now]
                    if existing_logs < len(due_slots):
                        attempt_num = existing_logs + 1
                        briefing = generate_morning_briefing(session, user, uset, today_str)
                        title = (
                            f"Morning Briefing ({today_str})"
                            if attempt_num == 1
                            else f"Morning Briefing Reminder #{attempt_num} ({today_str})"
                        )
                        dispatch_notification(
                            db=session,
                            user_id=user.id,
                            title=title,
                            body=briefing["briefing_text"],
                            channel="morning_briefing",
                            dedup_key=f"{user.id}:morning_briefing:{today_str}:{attempt_num}",
                            extra_payload={
                                "notification_type": "morning_briefing",
                                "route": "my-day",
                                "date": today_str,
                                "attempt": attempt_num,
                                "actions": ["open", "acknowledge", "dismiss"],
                            },
                        )
                        sent_count += 1

            # --- 2. Nightly Review & Follow-up Reminders ---
            if uset.evening_notification_enabled:
                review_done = False
                if uset.evening_stop_on_complete:
                    review_done = (
                        session.query(DailyReview)
                        .filter(DailyReview.user_id == user.id, DailyReview.review_date == today_str)
                        .first()
                        is not None
                    )
                if not review_done:
                    ev_slots = _compute_attempt_slots(
                        local_now.date(),
                        tz,
                        uset.evening_review_time or "21:00",
                        uset.evening_repeat_enabled,
                        uset.evening_repeat_interval_minutes,
                        uset.evening_max_attempts,
                        uset.evening_end_time,
                    )
                    existing_ev_logs = (
                        session.query(NotificationLog)
                        .filter(
                            NotificationLog.user_id == user.id,
                            NotificationLog.channel == "evening_review",
                            NotificationLog.title.contains(today_str),
                        )
                        .count()
                    )
                    due_ev_slots = [s for s in ev_slots if s <= local_now]
                    if existing_ev_logs < len(due_ev_slots):
                        attempt_num = existing_ev_logs + 1
                        rev = generate_evening_review_snapshot(session, user, uset, today_str)
                        title = (
                            f"Evening Completion Review ({today_str})"
                            if attempt_num == 1
                            else f"Evening Review Follow-up #{attempt_num} ({today_str})"
                        )
                        dispatch_notification(
                            db=session,
                            user_id=user.id,
                            title=title,
                            body=(
                                f"Completed {rev['completed_count']}/{rev['total_planned']} activities "
                                f"({rev['completion_percentage']}%). Open Evening Review to reflect and plan tomorrow."
                            ),
                            channel="evening_review",
                            dedup_key=f"{user.id}:evening_review:{today_str}:{attempt_num}",
                            extra_payload={
                                "notification_type": "evening_review",
                                "route": "my-day",
                                "tab": "review",
                                "date": today_str,
                                "attempt": attempt_num,
                                "actions": ["open", "dismiss"],
                            },
                        )
                        sent_count += 1

            # --- 3. Morning Daily Intention & Follow-up Reminders ---
            if uset.intention_enabled:
                already_answered = uset.intention_answered_date == today_str
                if not already_answered:
                    existing_int = (
                        session.query(DailyIntention)
                        .filter(
                            DailyIntention.user_id == user.id,
                            DailyIntention.intention_date == today_str,
                            DailyIntention.status.in_(["saved", "skipped"]),
                        )
                        .first()
                    )
                    already_answered = existing_int is not None
                if not already_answered:
                    int_slots = _compute_attempt_slots(
                        local_now.date(),
                        tz,
                        uset.intention_time or "06:15",
                        uset.intention_repeat_enabled,
                        uset.intention_repeat_interval_minutes,
                        uset.intention_max_attempts,
                        uset.intention_end_time,
                    )
                    existing_int_logs = (
                        session.query(NotificationLog)
                        .filter(
                            NotificationLog.user_id == user.id,
                            NotificationLog.channel == "daily_intention",
                            NotificationLog.title.contains(today_str),
                        )
                        .count()
                    )
                    due_int_slots = [s for s in int_slots if s <= local_now]
                    if existing_int_logs < len(due_int_slots):
                        attempt_num = existing_int_logs + 1
                        title = (
                            f"Morning Daily Intention ({today_str})"
                            if attempt_num == 1
                            else f"Daily Intention Reminder #{attempt_num} ({today_str})"
                        )
                        dispatch_notification(
                            db=session,
                            user_id=user.id,
                            title=title,
                            body="Good Morning! What do you want to accomplish today? Open My Day to write or skip today's intention.",
                            channel="daily_intention",
                            dedup_key=f"{user.id}:daily_intention:{today_str}:{attempt_num}",
                            extra_payload={
                                "notification_type": "daily_intention",
                                "route": "my-day",
                                "date": today_str,
                                "attempt": attempt_num,
                                "actions": ["open", "dismiss"],
                            },
                        )
                        sent_count += 1

        session.commit()
    except Exception as exc:
        logger.exception("Error in daily briefing scheduler tick: %s", exc)
    finally:
        if owns_db:
            session.close()
    return sent_count


def _scheduler_tick() -> None:
    db = SessionLocal()
    try:
        process_due_reminders(db)
        if datetime.now(timezone.utc).minute == 0:
            cleanup_old_notifications(db)
    except Exception as exc:
        logger.exception("Error in reminder scheduler tick: %s", exc)
    finally:
        db.close()
    _check_daily_briefings()


def start_scheduler() -> None:
    global _scheduler
    if not settings.SCHEDULER_ENABLED or _scheduler is not None:
        return
    _scheduler = BackgroundScheduler(timezone="UTC")
    _scheduler.add_job(
        _scheduler_tick,
        "interval",
        seconds=max(5, settings.SCHEDULER_POLL_SECONDS),
        id="lifeos_reminder_poll",
        replace_existing=True,
    )
    _scheduler.start()
    logger.info("LifeOS background notification scheduler started (interval=%ss)", settings.SCHEDULER_POLL_SECONDS)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
