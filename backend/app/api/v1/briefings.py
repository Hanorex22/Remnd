"""Morning Briefing, Evening Completion Review, and Next-Day Planning endpoints."""

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.life import CalendarEvent, DailyReview
from app.models.reminders import NotificationLog
from app.models.study import StudyTopic
from app.models.tasks import Subtask, Task, WorkHistory
from app.models.user import User, UserSettings
from app.schemas.life import (
    ApproveNextDayScheduleRequest,
    DailyReviewSubmit,
    NextDayActionRequest,
    ProposeNextDayScheduleRequest,
)
from app.services.briefing_service import (
    generate_evening_review_snapshot,
    generate_morning_briefing,
    propose_next_day_schedule,
)
from app.services.reminder_engine import cancel_task_reminders, dispatch_notification

router = APIRouter(prefix="/briefings", tags=["Morning Briefing & Evening Review"])


@router.get("/morning")
def get_morning_briefing(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return generate_morning_briefing(db, current_user, uset, date)


@router.post("/morning/dispatch")
def dispatch_morning_briefing_now(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    briefing = generate_morning_briefing(db, current_user, uset, date)
    log = dispatch_notification(
        db=db,
        user_id=current_user.id,
        title=f"Morning Briefing ({briefing['date']})",
        body=briefing["briefing_text"],
        channel="morning_briefing",
        extra_payload={"route": "/my-day", "date": briefing["date"]},
    )
    db.commit()
    return {"notification_id": log.id, "briefing": briefing}


@router.post("/morning/open")
def mark_morning_briefing_opened(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Record that the user opened today's morning briefing and stop follow-ups if configured."""
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    tz_name = uset.timezone if uset else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    today_str = date or datetime.now(tz).strftime("%Y-%m-%d")
    if uset:
        uset.morning_opened_date = today_str
        if uset.morning_stop_on_ack:
            uset.morning_acknowledged_date = today_str
    db.commit()
    return {"opened": True, "acknowledged": bool(uset and uset.morning_acknowledged_date == today_str), "date": today_str}


@router.post("/morning/acknowledge")
def acknowledge_morning_briefing(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly acknowledge today's morning briefing so repeated reminders stop."""
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    tz_name = uset.timezone if uset else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    today_str = date or datetime.now(tz).strftime("%Y-%m-%d")
    if uset:
        uset.morning_acknowledged_date = today_str
        uset.morning_opened_date = uset.morning_opened_date or today_str
    db.query(NotificationLog).filter(
        NotificationLog.user_id == current_user.id,
        NotificationLog.channel == "morning_briefing",
        NotificationLog.title.contains(today_str),
    ).update({"is_read": True, "action_taken": "acknowledge"})
    db.commit()
    return {"acknowledged": True, "date": today_str}


@router.get("/evening")
def get_evening_review(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return generate_evening_review_snapshot(db, current_user, uset, date)


@router.post("/evening/submit")
def submit_evening_review(
    payload: DailyReviewSubmit,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    snapshot = generate_evening_review_snapshot(db, current_user, uset, payload.review_date)

    # Apply manual review activity markings
    completed = 0
    partial = 0
    incomplete = 0
    now = datetime.now(timezone.utc)

    for act in payload.activity_statuses:
        st = act.get("review_status", "not_completed")
        if st == "completed":
            completed += 1
        elif st == "partially_completed":
            partial += 1
        else:
            incomplete += 1

        if act.get("item_type") == "task" and act.get("id"):
            task = db.query(Task).filter(Task.id == act["id"], Task.user_id == current_user.id).first()
            if task:
                if st == "completed" and task.status != "completed":
                    task.status = "completed"
                    task.completed_at = now
                    db.add(
                        WorkHistory(
                            user_id=current_user.id,
                            task_id=task.id,
                            task_name=task.title,
                            description=task.description,
                            category_name="Evening Review",
                            actual_completion_date=now,
                            completion_time=now,
                            time_spent_minutes=task.estimated_minutes,
                            completion_status="completed",
                            achievement_details="Marked completed during Evening Review",
                        )
                    )
                elif st == "postponed":
                    task.status = "postponed"
                elif st == "partially_completed":
                    task.status = "in_progress"
                    rem_work = (act.get("remaining_work") or "").strip()
                    if rem_work:
                        marker = f"[Remaining work from {payload.review_date}]: {rem_work}"
                        if marker not in (task.notes or ""):
                            task.notes = f"{task.notes}\n{marker}".strip() if task.notes else marker
                elif st == "not_completed":
                    # Explicitly preserve incomplete task without deleting
                    if task.status == "completed":
                        task.status = "not_started"
                        task.completed_at = None
        elif act.get("item_type") == "study_topic" and act.get("id"):
            topic = db.query(StudyTopic).filter(StudyTopic.id == act["id"], StudyTopic.user_id == current_user.id).first()
            if topic:
                if st == "completed" and not topic.is_completed:
                    topic.is_completed = True
                    topic.status = "completed"
                    topic.completed_at = now
                elif st == "partially_completed":
                    topic.status = "in_progress"
                    rem_work = (act.get("remaining_work") or "").strip()
                    if rem_work:
                        topic.notes = f"{topic.notes}\n[Remaining]: {rem_work}".strip() if topic.notes else f"[Remaining]: {rem_work}"

    total = max(len(payload.activity_statuses), snapshot["total_planned"])
    if not payload.activity_statuses:
        completed = snapshot["completed_count"]
        partial = snapshot["partial_count"]
        incomplete = snapshot["incomplete_count"]
    pct = int(round((completed / total) * 100)) if total else 0

    review = DailyReview(
        user_id=current_user.id,
        review_date=payload.review_date,
        total_planned=total,
        completed_count=completed,
        incomplete_count=incomplete,
        partial_count=partial,
        completion_percentage=pct,
        total_study_minutes=snapshot["total_study_minutes"],
        focus_sessions_count=snapshot["focus_sessions_count"],
        habits_completed_count=snapshot["habits_completed_count"],
        accomplishments=payload.accomplishments,
        difficulties=payload.difficulties,
        improvements=payload.improvements,
        carry_forward_notes=payload.carry_forward_notes,
        activity_statuses=payload.activity_statuses,
        checkpoint_answers=payload.checkpoint_answers,
        carry_forward_selections=payload.carry_forward_selections,
    )
    db.add(review)

    # Also save reflection summary in Work History permanently
    if any([payload.accomplishments.strip(), payload.difficulties.strip(), payload.improvements.strip()]):
        db.add(
            WorkHistory(
                user_id=current_user.id,
                task_name=f"Daily Reflection ({payload.review_date})",
                description=f"Accomplishments: {payload.accomplishments}\nDifficulties: {payload.difficulties}\nImprovements: {payload.improvements}",
                category_name="Reflection",
                actual_completion_date=now,
                completion_time=now,
                time_spent_minutes=snapshot["total_study_minutes"],
                notes=payload.carry_forward_notes,
                completion_status="completed",
                achievement_details=f"Daily Completion: {pct}% ({completed}/{total})",
            )
        )

    db.commit()
    db.refresh(review)
    return {"message": "Evening review saved to Work History.", "review_id": review.id, "completion_percentage": pct}


@router.post("/evening/next-day-action")
def apply_next_day_action(
    payload: NextDayActionRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicit user-approved action on unfinished items: carry_forward | reschedule | skip | delete | break_down."""
    target_date_str = payload.target_date or (datetime.now(timezone.utc).date() + timedelta(days=1)).strftime("%Y-%m-%d")
    target_dt = datetime.strptime(target_date_str, "%Y-%m-%d").replace(hour=9, minute=0, tzinfo=timezone.utc)
    action = payload.action.lower()

    if payload.item_type == "study_topic":
        topic = db.query(StudyTopic).filter(StudyTopic.id == payload.item_id, StudyTopic.user_id == current_user.id).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Study topic not found")
        if action in {"carry_forward", "reschedule"}:
            topic.scheduled_date = target_date_str
            topic.status = "rescheduled"
        elif action == "skip":
            topic.status = "skipped"
        elif action == "delete":
            db.delete(topic)
        db.commit()
        return {"message": f"Applied '{action}' to study topic."}

    task = db.query(Task).filter(Task.id == payload.item_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    if action in {"carry_forward", "reschedule"}:
        task.due_date = target_dt
        task.status = "not_started"
    elif action == "skip":
        task.status = "postponed"
    elif action == "delete":
        task.deleted_at = datetime.now(timezone.utc)
    elif action == "break_down":
        titles = payload.subtask_titles or [f"{task.title} – Part 1", f"{task.title} – Part 2"]
        for idx, title in enumerate(titles):
            db.add(Subtask(task_id=task.id, user_id=current_user.id, title=title, position=len(task.subtasks) + idx))
        task.due_date = target_dt
    else:
        raise HTTPException(status_code=400, detail="Unsupported action")

    db.commit()
    return {"message": f"Applied '{action}' to task."}


@router.post("/evening/propose-schedule")
def propose_evening_next_day_schedule(
    payload: ProposeNextDayScheduleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate a conflict-free proposed schedule for selected carry-forward tasks around tomorrow's events."""
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return propose_next_day_schedule(
        db=db,
        user=current_user,
        user_settings=uset,
        items=[it.model_dump() for it in payload.items],
        target_date_str=payload.target_date,
    )


@router.post("/evening/approve-schedule")
def approve_evening_next_day_schedule(
    payload: ApproveNextDayScheduleRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Save approved next-day schedule in a single transaction without duplicating tasks
    or overwriting existing calendar events.
    """
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    tz_name = uset.timezone if uset else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    target_date = datetime.strptime(payload.target_date, "%Y-%m-%d").date()
    saved_slots = []

    for slot in payload.slots:
        sh, sm = [int(x) for x in slot.start_time.split(":")[:2]]
        start_local = datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=sh, minutes=sm)
        start_utc = start_local.astimezone(timezone.utc)
        end_utc = start_utc + timedelta(minutes=max(15, slot.duration_minutes))

        if slot.item_type == "study_topic":
            topic = db.query(StudyTopic).filter(StudyTopic.id == slot.id, StudyTopic.user_id == current_user.id).first()
            if topic:
                topic.scheduled_date = payload.target_date
                topic.scheduled_start_time = slot.start_time
                topic.status = "rescheduled"
                if slot.remaining_work:
                    topic.notes = f"{topic.notes}\n[Carried forward]: {slot.remaining_work}".strip() if topic.notes else f"[Carried forward]: {slot.remaining_work}"

                existing_ev = (
                    db.query(CalendarEvent)
                    .filter(
                        CalendarEvent.user_id == current_user.id,
                        CalendarEvent.study_topic_id == topic.id,
                        CalendarEvent.deleted_at.is_(None),
                    )
                    .first()
                )
                if existing_ev:
                    existing_ev.start_at = start_utc
                    existing_ev.end_at = end_utc
                else:
                    db.add(
                        CalendarEvent(
                            user_id=current_user.id,
                            study_topic_id=topic.id,
                            title=slot.title,
                            category="study",
                            color="#6366f1",
                            start_at=start_utc,
                            end_at=end_utc,
                        )
                    )
        else:
            task = db.query(Task).filter(Task.id == slot.id, Task.user_id == current_user.id).first()
            if task:
                task.due_date = start_utc
                task.start_date = start_utc
                task.estimated_minutes = slot.duration_minutes
                if slot.title.strip():
                    task.title = slot.title.strip()
                if slot.remaining_work:
                    marker = f"[Carried forward to {payload.target_date}]: {slot.remaining_work}"
                    if marker not in (task.notes or ""):
                        task.notes = f"{task.notes}\n{marker}".strip() if task.notes else marker
                if task.status == "completed":
                    task.status = "not_started"
                    task.completed_at = None

                existing_ev = (
                    db.query(CalendarEvent)
                    .filter(
                        CalendarEvent.user_id == current_user.id,
                        CalendarEvent.task_id == task.id,
                        CalendarEvent.deleted_at.is_(None),
                    )
                    .first()
                )
                if existing_ev:
                    existing_ev.start_at = start_utc
                    existing_ev.end_at = end_utc
                    existing_ev.title = task.title
                else:
                    db.add(
                        CalendarEvent(
                            user_id=current_user.id,
                            task_id=task.id,
                            title=task.title,
                            category="personal",
                            color="#10b981",
                            start_at=start_utc,
                            end_at=end_utc,
                        )
                    )

        saved_slots.append(slot.model_dump())

    if payload.review_date:
        rev = (
            db.query(DailyReview)
            .filter(DailyReview.user_id == current_user.id, DailyReview.review_date == payload.review_date)
            .order_by(DailyReview.created_at.desc())
            .first()
        )
        if rev:
            rev.approved_next_day_schedule = saved_slots

    db.commit()
    return {"message": f"Approved and scheduled {len(saved_slots)} item(s) for {payload.target_date}.", "scheduled": saved_slots}


@router.post("/test-notification")
def send_test_notification(
    channel: str = "morning_briefing",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Send a test notification to verify permissions and delivery pipeline."""
    log = dispatch_notification(
        db=db,
        user_id=current_user.id,
        title="LifeOS Test Notification",
        body=f"Your {channel.replace('_', ' ')} notification pipeline is active and working.",
        channel=channel,
        extra_payload={"route": "/my-day", "test": True},
    )
    db.commit()
    return {"message": "Test notification dispatched.", "notification_id": log.id}
