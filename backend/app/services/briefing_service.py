"""Morning Briefing, Evening Review, and Smart Next-Day Planning services."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.models.life import CalendarEvent, DailyReview, FocusSession, Habit, HabitLog
from app.models.reminders import Reminder
from app.models.study import StudyTopic
from app.models.tasks import Task, WorkHistory
from app.models.user import User, UserSettings


def _user_today_str(user_settings: Optional[UserSettings], date_override: Optional[str] = None) -> str:
    if date_override:
        return date_override
    tz_name = user_settings.timezone if user_settings else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    return datetime.now(tz).strftime("%Y-%m-%d")


def _parse_date_match(dt: Optional[datetime], target_date_str: str, tz_name: str) -> bool:
    if not dt:
        return False
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz).strftime("%Y-%m-%d") == target_date_str


def generate_morning_briefing(
    db: Session,
    user: User,
    user_settings: Optional[UserSettings],
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Build a dynamic, personalized Morning Briefing reflecting the user's latest schedule."""
    tz_name = user_settings.timezone if user_settings else "UTC"
    today_str = _user_today_str(user_settings, target_date)
    today_date = datetime.strptime(today_str, "%Y-%m-%d").date()

    tasks = (
        db.query(Task)
        .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status != "cancelled")
        .all()
    )

    today_tasks = [
        t
        for t in tasks
        if t.status != "completed"
        and (
            _parse_date_match(t.due_date, today_str, tz_name)
            or _parse_date_match(t.start_date, today_str, tz_name)
        )
    ]

    carried_forward = [
        t
        for t in tasks
        if t.status not in {"completed", "cancelled"}
        and t.due_date is not None
        and t.due_date.date() < today_date
    ]

    important_deadlines = [
        t
        for t in tasks
        if t.status != "completed"
        and t.due_date is not None
        and today_date <= t.due_date.date() <= (today_date + timedelta(days=2))
        and (t.priority in {"high", "urgent"} or t.is_important or t.is_urgent)
    ]

    study_topics = (
        db.query(StudyTopic)
        .filter(
            StudyTopic.user_id == user.id,
            StudyTopic.deleted_at.is_(None),
            StudyTopic.scheduled_date == today_str,
            StudyTopic.is_completed == False,  # noqa: E712
        )
        .order_by(StudyTopic.scheduled_start_time.asc())
        .all()
    )

    reminders = (
        db.query(Reminder)
        .filter(
            Reminder.user_id == user.id,
            Reminder.deleted_at.is_(None),
            Reminder.is_active == True,  # noqa: E712
            Reminder.is_completed == False,  # noqa: E712
            Reminder.reminder_date == today_str,
        )
        .order_by(Reminder.exact_time.asc())
        .all()
    )

    habits = (
        db.query(Habit)
        .filter(Habit.user_id == user.id, Habit.deleted_at.is_(None), Habit.is_active == True)  # noqa: E712
        .all()
    )
    weekday = today_date.weekday()
    today_habits = [h for h in habits if weekday in (h.schedule_days or [0, 1, 2, 3, 4, 5, 6])]

    # Assemble unified timeline items
    timeline_items: List[Dict[str, Any]] = []
    for st in study_topics:
        timeline_items.append(
            {
                "id": st.id,
                "kind": "study",
                "title": st.title,
                "time": st.scheduled_start_time or "08:00",
                "priority": "high",
                "duration_minutes": st.estimated_minutes,
            }
        )
    for t in today_tasks:
        t_time = t.reminder_time or t.due_date or t.start_date
        hhmm = "09:00"
        if t_time:
            try:
                hhmm = t_time.astimezone(ZoneInfo(tz_name)).strftime("%H:%M")
            except Exception:
                hhmm = t_time.strftime("%H:%M")
        timeline_items.append(
            {
                "id": t.id,
                "kind": "task",
                "title": t.title,
                "time": hhmm,
                "priority": t.priority,
                "duration_minutes": t.estimated_minutes,
            }
        )
    for r in reminders:
        timeline_items.append(
            {
                "id": r.id,
                "kind": "reminder",
                "title": r.title,
                "time": r.exact_time,
                "priority": r.priority,
                "duration_minutes": 15,
            }
        )

    timeline_items.sort(key=lambda x: x["time"])

    priority_tasks = [
        {"id": t.id, "title": t.title, "priority": t.priority, "due_date": t.due_date.isoformat() if t.due_date else None}
        for t in sorted(
            today_tasks,
            key=lambda x: {"urgent": 0, "high": 1, "medium": 2, "low": 3}.get(x.priority, 4),
        )[:5]
    ]

    total_planned = len(today_tasks) + len(study_topics) + len(reminders) + len(today_habits)
    display_name = user.full_name or user.username
    date_label = today_date.strftime("%A, %B %d, %Y")

    lines = [f"Good morning, {display_name}!", f"Here is your plan for {date_label}.", ""]
    for idx, item in enumerate(timeline_items[:12], start=1):
        lines.append(f"{idx}. {item['title']} – {item['time']}")
    if not timeline_items:
        lines.append("No timed activities scheduled yet—use Quick Add or AI Scheduler to plan your day.")
    lines.append("")
    lines.append(f"You have {total_planned} planned activities today ({len(carried_forward)} carried forward).")

    return {
        "greeting": f"Good morning, {display_name}!",
        "date": today_str,
        "date_label": date_label,
        "briefing_text": "\n".join(lines),
        "total_planned": total_planned,
        "timeline": timeline_items,
        "priority_tasks": priority_tasks,
        "important_deadlines": [
            {"id": t.id, "title": t.title, "priority": t.priority, "due_date": t.due_date.isoformat() if t.due_date else None}
            for t in important_deadlines
        ],
        "study_activities": [
            {"id": s.id, "title": s.title, "time": s.scheduled_start_time, "minutes": s.estimated_minutes}
            for s in study_topics
        ],
        "personal_reminders": [
            {"id": r.id, "title": r.title, "time": r.exact_time, "repeat": r.repeat_interval_type}
            for r in reminders
        ],
        "habit_activities": [
            {"id": h.id, "title": h.title, "streak": h.current_streak, "time": h.reminder_time}
            for h in today_habits
        ],
        "carried_forward": [
            {"id": t.id, "title": t.title, "due_date": t.due_date.isoformat() if t.due_date else None, "priority": t.priority}
            for t in carried_forward
        ],
        "morning_acknowledged": bool(user_settings and user_settings.morning_acknowledged_date == today_str),
        "morning_opened": bool(user_settings and user_settings.morning_opened_date == today_str),
    }


def generate_evening_review_snapshot(
    db: Session,
    user: User,
    user_settings: Optional[UserSettings],
    target_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Assemble all daily activities, completion metrics, and unfinished suggestions (without auto-moving)."""
    tz_name = user_settings.timezone if user_settings else "UTC"
    today_str = _user_today_str(user_settings, target_date)

    tasks = (
        db.query(Task)
        .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status != "cancelled")
        .all()
    )
    day_tasks = [
        t
        for t in tasks
        if _parse_date_match(t.due_date, today_str, tz_name)
        or _parse_date_match(t.start_date, today_str, tz_name)
        or _parse_date_match(t.completed_at, today_str, tz_name)
    ]

    study_topics = (
        db.query(StudyTopic)
        .filter(StudyTopic.user_id == user.id, StudyTopic.deleted_at.is_(None), StudyTopic.scheduled_date == today_str)
        .all()
    )

    focus_sessions = (
        db.query(FocusSession)
        .filter(FocusSession.user_id == user.id, FocusSession.status == "completed")
        .all()
    )
    day_focus = [f for f in focus_sessions if _parse_date_match(f.started_at, today_str, tz_name)]
    total_focus_mins = sum(f.actual_minutes for f in day_focus)

    habit_logs = (
        db.query(HabitLog)
        .filter(HabitLog.user_id == user.id, HabitLog.log_date == today_str, HabitLog.completed == True)  # noqa: E712
        .all()
    )

    activities: List[Dict[str, Any]] = []
    completed_count = 0
    incomplete_count = 0
    partial_count = 0

    for t in day_tasks:
        st = "completed" if t.status == "completed" else ("postponed" if t.status == "postponed" else "not_completed")
        if st == "completed":
            completed_count += 1
        else:
            incomplete_count += 1
        activities.append(
            {
                "id": t.id,
                "item_type": "task",
                "title": t.title,
                "status": t.status,
                "review_status": st,
                "priority": t.priority,
                "estimated_minutes": t.estimated_minutes,
            }
        )

    for s in study_topics:
        st = "completed" if s.is_completed else "not_completed"
        if st == "completed":
            completed_count += 1
        else:
            incomplete_count += 1
        activities.append(
            {
                "id": s.id,
                "item_type": "study_topic",
                "title": s.title,
                "status": s.status,
                "review_status": st,
                "priority": "high",
                "estimated_minutes": s.estimated_minutes,
            }
        )

    total_planned = len(activities)
    completion_pct = int(round((completed_count / total_planned) * 100)) if total_planned else 0
    total_study_mins = sum(s.actual_minutes or s.estimated_minutes for s in study_topics if s.is_completed) + total_focus_mins

    existing_review = (
        db.query(DailyReview)
        .filter(DailyReview.user_id == user.id, DailyReview.review_date == today_str)
        .order_by(DailyReview.created_at.desc())
        .first()
    )

    unfinished = [a for a in activities if a["review_status"] != "completed"]

    return {
        "review_date": today_str,
        "total_planned": total_planned,
        "completed_count": completed_count,
        "incomplete_count": incomplete_count,
        "partial_count": partial_count,
        "completion_percentage": completion_pct,
        "total_study_minutes": total_study_mins,
        "focus_sessions_count": len(day_focus),
        "habits_completed_count": len(habit_logs),
        "activities": activities,
        "unfinished_suggestions": unfinished,
        "saved_review": {
            "accomplishments": existing_review.accomplishments if existing_review else "",
            "difficulties": existing_review.difficulties if existing_review else "",
            "improvements": existing_review.improvements if existing_review else "",
            "carry_forward_notes": existing_review.carry_forward_notes if existing_review else "",
            "checkpoint_answers": existing_review.checkpoint_answers if existing_review else {},
            "carry_forward_selections": existing_review.carry_forward_selections if existing_review else [],
            "approved_next_day_schedule": existing_review.approved_next_day_schedule if existing_review else [],
            "is_completed": existing_review is not None,
        },
    }


def propose_next_day_schedule(
    db: Session,
    user: User,
    user_settings: Optional[UserSettings],
    items: List[Dict[str, Any]],
    target_date_str: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Intelligently arrange selected carry-forward tasks around tomorrow's existing
    calendar events, study sessions, and tasks without overwriting or duplicating anything.
    """
    tz_name = user_settings.timezone if user_settings else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    if not target_date_str:
        target_date = datetime.now(tz).date() + timedelta(days=1)
        target_date_str = target_date.strftime("%Y-%m-%d")
    else:
        target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()

    # Determine available window from user study/working hours
    start_hhmm = (user_settings.study_hours_start if user_settings else "07:00") or "07:00"
    end_hhmm = (user_settings.study_hours_end if user_settings else "22:00") or "22:00"
    sh, sm = [int(x) for x in start_hhmm.split(":")[:2]]
    eh, em = [int(x) for x in end_hhmm.split(":")[:2]]

    window_start = datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=sh, minutes=sm)
    window_end = datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=eh, minutes=em)

    def _to_local_aware(dt: datetime) -> datetime:
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(tz)

    occupied: List[Dict[str, Any]] = []

    # 1. Existing CalendarEvents on target_date
    day_start_utc = window_start.astimezone(timezone.utc) - timedelta(hours=2)
    day_end_utc = window_end.astimezone(timezone.utc) + timedelta(hours=2)
    cal_events = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.user_id == user.id,
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start_at < day_end_utc,
            CalendarEvent.end_at > day_start_utc,
        )
        .all()
    )
    for ev in cal_events:
        s_loc = _to_local_aware(ev.start_at)
        e_loc = _to_local_aware(ev.end_at)
        if s_loc.date() == target_date or e_loc.date() == target_date:
            occupied.append(
                {
                    "title": ev.title,
                    "start": s_loc,
                    "end": e_loc,
                    "source": "calendar",
                }
            )

    # 2. Existing StudyTopics on target_date
    study_topics = (
        db.query(StudyTopic)
        .filter(StudyTopic.user_id == user.id, StudyTopic.scheduled_date == target_date_str, StudyTopic.is_completed == False)  # noqa: E712
        .all()
    )
    for st in study_topics:
        hhmm = st.scheduled_start_time or "08:00"
        th, tm = [int(x) for x in hhmm.split(":")[:2]]
        s_loc = datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=th, minutes=tm)
        e_loc = s_loc + timedelta(minutes=max(15, st.estimated_minutes or 45))
        occupied.append({"title": st.title, "start": s_loc, "end": e_loc, "source": "study"})

    # 3. Existing Tasks due on target_date (not being carried forward right now)
    selected_ids = {it["id"] for it in items}
    existing_tasks = (
        db.query(Task)
        .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status != "completed", Task.due_date.isnot(None))
        .all()
    )
    for tk in existing_tasks:
        if tk.id in selected_ids:
            continue
        due_loc = _to_local_aware(tk.due_date)
        if due_loc.date() == target_date:
            e_loc = due_loc + timedelta(minutes=max(15, tk.estimated_minutes or 30))
            occupied.append({"title": tk.title, "start": due_loc, "end": e_loc, "source": "task"})

    occupied.sort(key=lambda x: x["start"])

    # Order carried-forward items by priority
    prio_rank = {"urgent": 0, "high": 1, "medium": 2, "low": 3}
    ordered_items = sorted(items, key=lambda x: prio_rank.get((x.get("priority") or "medium").lower(), 2))

    break_mins = 10
    proposed_slots: List[Dict[str, Any]] = []
    unscheduled_warnings: List[str] = []
    probe = max(window_start, datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=8))

    for it in ordered_items:
        dur = max(15, int(it.get("duration_minutes") or 45))
        placed = False
        cur_probe = probe
        while cur_probe + timedelta(minutes=dur) <= window_end:
            cand_end = cur_probe + timedelta(minutes=dur)
            conflict = next((o for o in occupied if o["start"] < cand_end and o["end"] > cur_probe), None)
            if not conflict:
                proposed_slots.append(
                    {
                        "id": it["id"],
                        "item_type": it.get("item_type", "task"),
                        "title": it["title"],
                        "start_time": cur_probe.strftime("%H:%M"),
                        "end_time": cand_end.strftime("%H:%M"),
                        "duration_minutes": dur,
                        "priority": it.get("priority", "medium"),
                        "remaining_work": it.get("remaining_work", ""),
                        "has_conflict": False,
                    }
                )
                occupied.append({"title": it["title"], "start": cur_probe, "end": cand_end, "source": "proposed"})
                occupied.sort(key=lambda x: x["start"])
                probe = cand_end + timedelta(minutes=break_mins)
                placed = True
                break
            cur_probe = conflict["end"] + timedelta(minutes=break_mins)

        if not placed:
            unscheduled_warnings.append(
                f"Insufficient available time on {target_date_str} for '{it['title']}' ({dur}m). "
                f"Suggested alternate date: {(target_date + timedelta(days=1)).strftime('%Y-%m-%d')}."
            )

    return {
        "target_date": target_date_str,
        "existing_events": [
            {
                "title": o["title"],
                "start_time": o["start"].strftime("%H:%M"),
                "end_time": o["end"].strftime("%H:%M"),
                "source": o["source"],
            }
            for o in occupied
            if o["source"] != "proposed"
        ],
        "proposed_slots": proposed_slots,
        "warnings": unscheduled_warnings,
        "has_insufficient_time": len(unscheduled_warnings) > 0,
    }
