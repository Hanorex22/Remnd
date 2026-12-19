"""AI Personal Assistant Chat, Natural Language Task Parser, and Smart AI Scheduler."""

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.life import AIConversation, CalendarEvent, DailyIntention
from app.models.reminders import Reminder
from app.models.study import StudyPlan, StudyResource, StudySubject, StudyTopic
from app.models.tasks import Note, Task, WorkHistory
from app.models.user import User, UserSettings
from app.services.reminder_engine import compute_initial_trigger, sync_reminder_schedule
from app.services.resource_engine import recommend_resources_for_topic
from app.services.study_engine import process_and_generate_study_plan

settings = get_settings()

# In-memory confirmation store keyed by (user_id, action_id) for bulk safety gates
_PENDING_CONFIRMATIONS: Dict[str, Dict[str, Any]] = {}


def parse_natural_language_task(text: str, tz_name: str = "UTC") -> Dict[str, Any]:
    """Extract structured title, date, time, repeat interval, and priority from natural text."""
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    now_local = datetime.now(tz)
    target_date = now_local.date()
    low = text.lower()

    if "tomorrow" in low:
        target_date = target_date + timedelta(days=1)
    elif "next week" in low:
        target_date = target_date + timedelta(days=7)

    # Extract time like "7 pm", "7:30 am", "18:00", "at 6"
    exact_time = None
    m_time = re.search(r"\b(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b", low)
    if m_time:
        hr = int(m_time.group(1))
        mn = int(m_time.group(2) or 0)
        ampm = m_time.group(3)
        if ampm == "pm" and hr < 12:
            hr += 12
        elif ampm == "am" and hr == 12:
            hr = 0
        if 0 <= hr <= 23 and 0 <= mn <= 59:
            exact_time = f"{hr:02d}:{mn:02d}"

    # Extract repeat interval e.g. "every 30 minutes", "every 2 hours", "daily"
    repeat_type = "none"
    repeat_val = 0
    m_rep = re.search(r"every\s+(\d+)\s*(minute|minutes|min|mins|hour|hours|hr|hrs)", low)
    if m_rep:
        repeat_val = int(m_rep.group(1))
        unit = m_rep.group(2)
        repeat_type = "hours" if unit.startswith("h") else "minutes"
    elif "every day" in low or "daily" in low:
        repeat_type = "daily"
        repeat_val = 1
    elif "every week" in low or "weekly" in low:
        repeat_type = "weekly"
        repeat_val = 1

    priority = "medium"
    if any(w in low for w in ["urgent", "asap", "immediately", "critical"]):
        priority = "urgent"
    elif any(w in low for w in ["important", "high priority"]):
        priority = "high"

    # Clean title
    clean_title = re.sub(
        r"^(please\s+)?(add a reminder to|remind me to|remind me|add task to|create task|add a task to)\s+",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    clean_title = re.sub(r"\s+(tomorrow|today|every\s+\d+\s+\w+|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?)$", "", clean_title, flags=re.IGNORECASE).strip()
    if not clean_title:
        clean_title = text.strip()[:200]

    return {
        "title": clean_title[:250],
        "date": target_date.strftime("%Y-%m-%d"),
        "time": exact_time or "09:00",
        "has_explicit_time": exact_time is not None,
        "repeat_interval_type": repeat_type,
        "repeat_interval_value": repeat_val,
        "priority": priority,
    }


def detect_calendar_conflicts(
    db: Session,
    user_id: str,
    start_at: datetime,
    end_at: datetime,
    exclude_event_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Detect overlapping CalendarEvents and suggest nearest conflict-free slots."""
    q = db.query(CalendarEvent).filter(
        CalendarEvent.user_id == user_id,
        CalendarEvent.deleted_at.is_(None),
        CalendarEvent.start_at < end_at,
        CalendarEvent.end_at > start_at,
    )
    if exclude_event_id:
        q = q.filter(CalendarEvent.id != exclude_event_id)

    conflicts = q.all()
    if not conflicts:
        return {"has_conflicts": False, "conflicts": [], "suggested_slots": []}

    def _aware(dt: datetime) -> datetime:
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    start_utc = _aware(start_at)
    end_utc = _aware(end_at)
    duration = end_utc - start_utc
    # Find up to 3 alternative slots on the same day or next day
    day_start = start_utc.replace(hour=7, minute=0, second=0, microsecond=0)
    day_events = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.user_id == user_id,
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start_at >= day_start,
            CalendarEvent.start_at <= day_start + timedelta(days=2),
        )
        .order_by(CalendarEvent.start_at.asc())
        .all()
    )

    suggestions: List[Dict[str, str]] = []
    probe = max(start_utc, day_start)
    for _ in range(48):
        probe_end = probe + duration
        overlaps = any(_aware(ev.start_at) < probe_end and _aware(ev.end_at) > probe for ev in day_events)
        if not overlaps and 6 <= probe.hour <= 22:
            suggestions.append({"start_at": probe.isoformat(), "end_at": probe_end.isoformat()})
            if len(suggestions) >= 3:
                break
        probe += timedelta(minutes=30)

    return {
        "has_conflicts": True,
        "conflicts": [
            {
                "id": c.id,
                "title": c.title,
                "start_at": c.start_at.isoformat(),
                "end_at": c.end_at.isoformat(),
            }
            for c in conflicts
        ],
        "suggested_slots": suggestions,
    }


def generate_smart_schedule_recommendations(
    db: Session, user: User, user_settings: Optional[UserSettings]
) -> Dict[str, Any]:
    """
    Smart AI Scheduler: orders pending tasks by urgency, importance, deadline,
    difficulty/energy match, detects overloaded days, and recommends time blocks
    without overwriting existing events.
    """
    tz_name = user_settings.timezone if user_settings else "UTC"
    high_energy = user_settings.high_energy_period if user_settings else "morning"
    tasks = (
        db.query(Task)
        .filter(
            Task.user_id == user.id,
            Task.deleted_at.is_(None),
            Task.status.in_(["not_started", "in_progress", "postponed"]),
        )
        .all()
    )

    priority_weight = {"urgent": 40, "high": 30, "medium": 20, "low": 10}
    now = datetime.now(timezone.utc)

    scored = []
    total_mins = 0
    for t in tasks:
        score = priority_weight.get(t.priority, 15)
        if t.is_urgent:
            score += 20
        if t.is_important:
            score += 15
        if t.due_date:
            due = t.due_date if t.due_date.tzinfo else t.due_date.replace(tzinfo=timezone.utc)
            hrs_left = (due - now).total_seconds() / 3600
            if hrs_left < 0:
                score += 35  # Overdue
            elif hrs_left <= 24:
                score += 25
            elif hrs_left <= 72:
                score += 12
        if t.energy_level == "high":
            slot_hint = "08:00-11:00" if high_energy == "morning" else ("14:00-17:00" if high_energy == "afternoon" else "19:00-22:00")
        else:
            slot_hint = "13:00-17:00"
        total_mins += t.estimated_minutes
        scored.append(
            {
                "task_id": t.id,
                "title": t.title,
                "priority": t.priority,
                "estimated_minutes": t.estimated_minutes,
                "energy_level": t.energy_level,
                "recommended_window": slot_hint,
                "score": score,
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    overloaded = total_mins > 480  # > 8 hours of active tasks queued

    suggestions = []
    if overloaded:
        suggestions.append(
            f"Workload alert: {total_mins} minutes ({total_mins / 60:.1f}h) queued. Consider deferring low-priority items to tomorrow."
        )
    else:
        suggestions.append("Your current task queue fits comfortably within a standard productive day.")

    return {
        "timezone": tz_name,
        "high_energy_period": high_energy,
        "total_queued_minutes": total_mins,
        "is_overloaded": overloaded,
        "recommended_order": scored[:15],
        "suggestions": suggestions,
    }


async def handle_assistant_message(
    db: Session,
    user: User,
    user_settings: Optional[UserSettings],
    session_id: str,
    message: str,
    confirm_action_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Process natural language commands safely with real DB execution and confirmation gates."""
    tz_name = user_settings.timezone if user_settings else "UTC"
    try:
        tz = ZoneInfo(tz_name)
    except Exception:
        tz = ZoneInfo("UTC")

    # Save user turn
    db.add(AIConversation(user_id=user.id, session_id=session_id, role="user", content=message))
    db.flush()

    actions_taken: List[Dict[str, Any]] = []
    pending_conf: Optional[Dict[str, Any]] = None
    reply = ""

    # 0. Respect AI Assistant enable toggle
    if user_settings and not user_settings.ai_enabled:
        reply = "AI Personal Assistant is currently disabled in Settings. Re-enable it in Settings > AI Personal Assistant."
        db.add(AIConversation(user_id=user.id, session_id=session_id, role="assistant", content=reply, actions_taken=[]))
        db.commit()
        return {"reply": reply, "actions_taken": [], "pending_confirmation": None}

    # 1. Handle explicit confirmation of a previous action
    if confirm_action_id and confirm_action_id in _PENDING_CONFIRMATIONS:
        action_spec = _PENDING_CONFIRMATIONS.pop(confirm_action_id)
        if action_spec["user_id"] != user.id:
            reply = "Confirmation rejected: action belongs to another session."
        elif action_spec["kind"] == "create_reminder":
            p = action_spec["parsed"]
            rem = Reminder(
                user_id=user.id,
                title=p["title"],
                description=f"Created by AI Assistant: {action_spec['raw']}",
                reminder_date=p["date"],
                exact_time=p["time"],
                repeat_interval_type=p["repeat_interval_type"],
                repeat_interval_value=p["repeat_interval_value"],
                priority=p["priority"],
                timezone=tz_name,
                is_active=True,
            )
            rem.next_trigger_at = compute_initial_trigger(rem)
            db.add(rem)
            db.flush()
            sync_reminder_schedule(db, rem)
            actions_taken.append({"type": "create_reminder", "reminder_id": rem.id, "title": rem.title, "approved": True})
            reply = f"Created reminder \"{rem.title}\" for {rem.reminder_date} at {rem.exact_time}."
        elif action_spec["kind"] == "create_task":
            p = action_spec["parsed"]
            existing = (
                db.query(Task)
                .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.title.ilike(p["title"]))
                .first()
            )
            if existing:
                reply = f"Skipped creating duplicate task \"{p['title']}\" — an active task with that title already exists."
            else:
                due_dt = datetime.strptime(p["date"], "%Y-%m-%d").replace(hour=17, tzinfo=tz).astimezone(timezone.utc)
                tk = Task(
                    user_id=user.id,
                    title=p["title"],
                    priority=p["priority"],
                    estimated_minutes=45,
                    due_date=due_dt,
                )
                db.add(tk)
                db.flush()
                actions_taken.append({"type": "create_task", "task_id": tk.id, "title": tk.title, "approved": True})
                reply = f"Created task \"{tk.title}\" (Priority: {tk.priority}, Due: {p['date']})."
        elif action_spec["kind"] == "create_study_plan":
            topic_name = action_spec["topic_name"]
            today_str = datetime.now(tz).strftime("%Y-%m-%d")
            raw_syllabus = (
                f"{topic_name}:\n"
                f"- {topic_name} Fundamentals & Setup\n"
                f"- Core Concepts & Syntax\n"
                f"- Practical Exercises & Mini Project\n"
                f"- Review & Assessment\n"
            )
            plan = StudyPlan(
                user_id=user.id,
                title=f"{topic_name} Study Plan",
                raw_content=raw_syllabus,
                line_count=len(raw_syllabus.splitlines()),
                start_date=today_str,
                available_hours_per_day=2.0,
            )
            db.add(plan)
            db.flush()
            await process_and_generate_study_plan(db, plan, user_settings)
            actions_taken.append({"type": "create_study_plan", "study_plan_id": plan.id, "title": plan.title, "approved": True})
            reply = f"Created study plan \"{plan.title}\" starting {today_str} in Study Planner."
        elif action_spec["kind"] == "bulk_reschedule":
            tomorrow = datetime.now(tz) + timedelta(days=1)
            updated = 0
            for tid in action_spec["task_ids"]:
                t = db.query(Task).filter(Task.id == tid, Task.user_id == user.id).first()
                if t:
                    t.due_date = tomorrow.replace(hour=10, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
                    t.status = "postponed"
                    updated += 1
            actions_taken.append({"type": "bulk_reschedule", "count": updated, "approved": True})
            reply = f"Rescheduled {updated} incomplete task(s) to tomorrow at 10:00 AM."
        elif action_spec["kind"] == "bulk_delete":
            now = datetime.now(timezone.utc)
            deleted = 0
            for tid in action_spec["task_ids"]:
                t = db.query(Task).filter(Task.id == tid, Task.user_id == user.id).first()
                if t:
                    t.deleted_at = now
                    deleted += 1
            actions_taken.append({"type": "bulk_delete", "count": deleted, "approved": True})
            reply = f"Moved {deleted} task(s) to trash (you can restore them anytime)."
        db.add(AIConversation(user_id=user.id, session_id=session_id, role="assistant", content=reply, actions_taken=actions_taken))
        db.commit()
        return {"reply": reply, "actions_taken": actions_taken, "pending_confirmation": None}

    low = message.lower().strip()

    # 2. Bulk delete / bulk reschedule MUST confirm before executing
    if any(p in low for p in ["delete all", "remove all", "clear all tasks"]):
        tasks = db.query(Task).filter(Task.user_id == user.id, Task.deleted_at.is_(None)).all()
        if not tasks:
            reply = "You have no active tasks to delete."
        else:
            aid = str(uuid.uuid4())
            _PENDING_CONFIRMATIONS[aid] = {
                "user_id": user.id,
                "kind": "bulk_delete",
                "task_ids": [t.id for t in tasks],
            }
            pending_conf = {
                "action_id": aid,
                "kind": "bulk_delete",
                "message": f"Confirm deleting {len(tasks)} task(s)?",
                "count": len(tasks),
            }
            reply = f"This will move {len(tasks)} tasks to trash. Please confirm before I proceed."

    elif ("reschedule" in low or "move" in low) and any(w in low for w in ["incomplete", "pending", "unfinished", "all", "tomorrow"]):
        incomplete = (
            db.query(Task)
            .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status.in_(["not_started", "in_progress"]))
            .all()
        )
        if not incomplete:
            reply = "You have no incomplete tasks to reschedule."
        else:
            aid = str(uuid.uuid4())
            _PENDING_CONFIRMATIONS[aid] = {
                "user_id": user.id,
                "kind": "bulk_reschedule",
                "task_ids": [t.id for t in incomplete],
            }
            pending_conf = {
                "action_id": aid,
                "kind": "bulk_reschedule",
                "message": f"Confirm rescheduling {len(incomplete)} incomplete task(s) to tomorrow?",
                "count": len(incomplete),
            }
            reply = f"Found {len(incomplete)} incomplete task(s). Confirm if you want me to reschedule all of them to tomorrow."

    # 3. Create reminder / recurring reminder (confirmation-gated when enabled)
    elif any(w in low for w in ["remind me", "add a reminder", "set reminder", "set a reminder"]):
        parsed = parse_natural_language_task(message, tz_name)
        require_conf = user_settings.ai_require_confirmation if user_settings else True
        if require_conf:
            aid = str(uuid.uuid4())
            _PENDING_CONFIRMATIONS[aid] = {
                "user_id": user.id,
                "kind": "create_reminder",
                "parsed": parsed,
                "raw": message,
            }
            pending_conf = {
                "action_id": aid,
                "kind": "create_reminder",
                "message": f"Create reminder \"{parsed['title']}\" on {parsed['date']} at {parsed['time']}?",
                "count": 1,
            }
            reply = (
                f"I can create this reminder:\n"
                f"Task: {parsed['title']}\nDate: {parsed['date']}\nTime: {parsed['time']}\n"
                f"Please confirm to save it."
            )
        else:
            rem = Reminder(
                user_id=user.id,
                title=parsed["title"],
                description=f"Created by AI Assistant: {message}",
                reminder_date=parsed["date"],
                exact_time=parsed["time"],
                repeat_interval_type=parsed["repeat_interval_type"],
                repeat_interval_value=parsed["repeat_interval_value"],
                priority=parsed["priority"],
                timezone=tz_name,
                is_active=True,
            )
            rem.next_trigger_at = compute_initial_trigger(rem)
            db.add(rem)
            db.flush()
            sync_reminder_schedule(db, rem)
            actions_taken.append({"type": "create_reminder", "reminder_id": rem.id, "title": rem.title})
            reply = f"Saved reminder \"{rem.title}\" for {rem.reminder_date} at {rem.exact_time}."

    # 3b. Create task (confirmation-gated + duplicate check)
    elif any(w in low for w in ["add a task", "add task", "create task", "create a task"]):
        parsed = parse_natural_language_task(message, tz_name)
        existing = (
            db.query(Task)
            .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.title.ilike(parsed["title"]))
            .first()
        )
        if existing:
            reply = f"A task titled \"{existing.title}\" already exists in your active To-Do List."
        else:
            require_conf = user_settings.ai_require_confirmation if user_settings else True
            if require_conf:
                aid = str(uuid.uuid4())
                _PENDING_CONFIRMATIONS[aid] = {
                    "user_id": user.id,
                    "kind": "create_task",
                    "parsed": parsed,
                }
                pending_conf = {
                    "action_id": aid,
                    "kind": "create_task",
                    "message": f"Create task \"{parsed['title']}\" (Due: {parsed['date']}, Priority: {parsed['priority']})?",
                    "count": 1,
                }
                reply = f"I can create this task:\nTitle: {parsed['title']}\nDue: {parsed['date']}\nPriority: {parsed['priority']}\nPlease confirm."
            else:
                due_dt = datetime.strptime(parsed["date"], "%Y-%m-%d").replace(hour=17, tzinfo=tz).astimezone(timezone.utc)
                tk = Task(user_id=user.id, title=parsed["title"], priority=parsed["priority"], estimated_minutes=45, due_date=due_dt)
                db.add(tk)
                db.flush()
                actions_taken.append({"type": "create_task", "task_id": tk.id, "title": tk.title})
                reply = f"Created task \"{tk.title}\" for {parsed['date']}."

    # 3c. Create study plan (confirmation-gated)
    elif "create" in low and "study plan" in low:
        topic_name = re.sub(r".*study plan\s*(for|about|on)?\s*", "", message, flags=re.IGNORECASE).strip(" .:-") or "General Study"
        aid = str(uuid.uuid4())
        _PENDING_CONFIRMATIONS[aid] = {"user_id": user.id, "kind": "create_study_plan", "topic_name": topic_name}
        pending_conf = {
            "action_id": aid,
            "kind": "create_study_plan",
            "message": f"Create a structured study plan for \"{topic_name}\"?",
            "count": 1,
        }
        reply = f"I can generate a structured study plan for \"{topic_name}\" in Study Planner. Confirm to create it."

    # 4. Break project into N tasks
    elif "break" in low and ("task" in low or "project" in low):
        m_num = re.search(r"(\d+)\s+tasks?", low)
        count = max(3, min(30, int(m_num.group(1)) if m_num else 10))
        proj_name = re.sub(r".*break\s+(this\s+)?(project\s+)?", "", message, flags=re.IGNORECASE)
        proj_name = re.sub(r"into\s+\d+\s+tasks?", "", proj_name, flags=re.IGNORECASE).strip(" .:-") or "Project Milestone"
        phases = ["Define requirements & scope", "Architecture & setup", "Core implementation", "Integration & edge cases", "Testing & QA", "Documentation & launch"]
        created_ids = []
        for i in range(count):
            phase = phases[min(len(phases) - 1, int(i * len(phases) / count))]
            t = Task(
                user_id=user.id,
                title=f"{proj_name} – Step {i + 1}: {phase}",
                priority="high" if i < 2 else "medium",
                estimated_minutes=45,
                due_date=(datetime.now(tz) + timedelta(days=i // 2 + 1)).astimezone(timezone.utc),
            )
            db.add(t)
            db.flush()
            created_ids.append(t.id)
        actions_taken.append({"type": "create_tasks_batch", "count": len(created_ids)})
        reply = f"Created {len(created_ids)} actionable tasks for \"{proj_name}\" and scheduled them across upcoming days."

    # 5. Create 7-day revision plan
    elif "revision plan" in low or "revise" in low and "day" in low:
        topics = db.query(StudyTopic).filter(StudyTopic.user_id == user.id).limit(14).all()
        plan_lines = []
        today = datetime.now(tz).date()
        for d_idx in range(7):
            d_str = (today + timedelta(days=d_idx)).strftime("%Y-%m-%d")
            if topics:
                slice_topics = [t.title for t in topics[d_idx * 2 : d_idx * 2 + 2]] or [topics[d_idx % len(topics)].title]
                plan_lines.append(f"Day {d_idx + 1} ({d_str}): Revise {', '.join(slice_topics)}")
            else:
                plan_lines.append(f"Day {d_idx + 1} ({d_str}): Active recall + practice problems + summary notes")
        reply = "Here is your 7-day revision plan:\n" + "\n".join(plan_lines)

    # 5b. Create daily schedule / organize pending work
    elif "daily schedule" in low or ("organize" in low and "pending" in low):
        rec = generate_smart_schedule_recommendations(db, user, user_settings)
        ordered = rec["recommended_order"][:8]
        if not ordered:
            reply = "You have no pending tasks to schedule right now."
        else:
            lines = [f"- {it['recommended_window']}: {it['title']} ({it['estimated_minutes']}m, {it['priority']})" for it in ordered]
            reply = (
                f"Suggested Daily Schedule ({rec['total_queued_minutes']}m queued):\n"
                + "\n".join(lines)
                + ("\n\n" + "\n".join(rec["suggestions"]) if rec["suggestions"] else "")
            )

    # 5c. Overdue tasks
    elif "overdue" in low:
        now_utc = datetime.now(timezone.utc)
        overdue = (
            db.query(Task)
            .filter(
                Task.user_id == user.id,
                Task.deleted_at.is_(None),
                Task.status != "completed",
                Task.due_date.isnot(None),
                Task.due_date < now_utc,
            )
            .order_by(Task.due_date.asc())
            .all()
        )
        if not overdue:
            reply = "Great news — you have no overdue tasks."
        else:
            lines = "\n".join(f"- [{t.priority.upper()}] {t.title} (due {t.due_date.strftime('%Y-%m-%d')})" for t in overdue[:15])
            reply = f"You have {len(overdue)} overdue task(s):\n{lines}"

    # 5d. Recommend resources / what should I study today?
    elif ("recommend" in low and "resource" in low) or ("study" in low and "today" in low):
        today_str = datetime.now(tz).strftime("%Y-%m-%d")
        topics = (
            db.query(StudyTopic)
            .filter(StudyTopic.user_id == user.id, StudyTopic.deleted_at.is_(None), StudyTopic.scheduled_date == today_str, StudyTopic.is_completed == False)  # noqa: E712
            .all()
        )
        if not topics:
            topics = (
                db.query(StudyTopic)
                .filter(StudyTopic.user_id == user.id, StudyTopic.deleted_at.is_(None), StudyTopic.is_completed == False)  # noqa: E712
                .order_by(StudyTopic.scheduled_date.asc())
                .limit(3)
                .all()
            )
        if not topics:
            reply = "You have no active study topics right now. Create a study plan in Study Planner to get tailored resource recommendations."
        else:
            sections = []
            for tp in topics[:3]:
                recs = recommend_resources_for_topic(tp, "Study", verify_live=False, limit=3)
                rec_lines = "\n".join(f"  • {r['platform_name']} ({r['pricing_tier']}): {r['url']}" for r in recs)
                sections.append(f"Topic: {tp.title} ({tp.scheduled_date or 'Unscheduled'})\n{rec_lines}")
            reply = "Recommended Learning Resources for your Study Topics:\n\n" + "\n\n".join(sections)

    # 6. Query today's pending activities
    elif "pending" in low or ("complete" in low and "today" in low) or ("today" in low and ("activity" in low or "activities" in low or "task" in low)):
        pending = (
            db.query(Task)
            .filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status.in_(["not_started", "in_progress"]))
            .order_by(Task.due_date.asc())
            .limit(15)
            .all()
        )
        if not pending:
            reply = "You have zero pending tasks right now."
        else:
            items = "\n".join(f"- [{t.priority.upper()}] {t.title}" for t in pending)
            reply = f"You have {len(pending)} pending task(s):\n{items}"

    # 7. What should I study tomorrow?
    elif "study" in low and "tomorrow" in low:
        tom_str = (datetime.now(tz).date() + timedelta(days=1)).strftime("%Y-%m-%d")
        topics = (
            db.query(StudyTopic)
            .filter(StudyTopic.user_id == user.id, StudyTopic.scheduled_date == tom_str, StudyTopic.is_completed == False)  # noqa: E712
            .all()
        )
        if topics:
            lines = "\n".join(f"- {t.scheduled_start_time or '09:00'}: {t.title} ({t.estimated_minutes}m)" for t in topics)
            reply = f"Tomorrow ({tom_str}) study schedule:\n{lines}"
        else:
            upcoming = (
                db.query(StudyTopic)
                .filter(StudyTopic.user_id == user.id, StudyTopic.is_completed == False)  # noqa: E712
                .order_by(StudyTopic.scheduled_date.asc())
                .limit(5)
                .all()
            )
            if upcoming:
                lines = "\n".join(f"- {t.scheduled_date or 'Unscheduled'}: {t.title}" for t in upcoming)
                reply = f"No topics specifically scheduled for tomorrow ({tom_str}), but your next upcoming topics are:\n{lines}"
            else:
                reply = f"You have no pending study topics scheduled for {tom_str}. Upload or create a study plan in Study Planner!"

    # 8. What did I complete yesterday?
    elif "complete" in low and "yesterday" in low:
        yest = (datetime.now(tz).date() - timedelta(days=1)).strftime("%Y-%m-%d")
        hist = db.query(WorkHistory).filter(WorkHistory.user_id == user.id).order_by(WorkHistory.completion_time.desc()).limit(100).all()
        yest_items = [h for h in hist if h.actual_completion_date.astimezone(tz).strftime("%Y-%m-%d") == yest]
        if not yest_items:
            reply = f"No completed work records found for yesterday ({yest})."
        else:
            lines = "\n".join(f"- {h.task_name} ({h.category_name}, {h.time_spent_minutes}m)" for h in yest_items)
            reply = f"Completed on {yest}:\n{lines}"

    # 9. Weekly progress
    elif "weekly progress" in low or ("progress" in low and "week" in low):
        week_ago = datetime.now(timezone.utc) - timedelta(days=7)
        completed = db.query(WorkHistory).filter(WorkHistory.user_id == user.id, WorkHistory.completion_time >= week_ago).count()
        pending = db.query(Task).filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status != "completed").count()
        reply = f"Weekly Progress (last 7 days): {completed} completed activities recorded in Work History, with {pending} active tasks remaining."

    # 10. Search or summarize notes (never modifies original notes)
    elif ("find" in low or "search" in low or "summarize" in low) and "note" in low:
        stop_words = {"find", "my", "previous", "study", "notes", "note", "search", "for", "summarize", "about", "the", "on"}
        keywords = [w for w in re.findall(r"[a-zA-Z0-9]+", low) if w not in stop_words]
        notes = db.query(Note).filter(Note.user_id == user.id, Note.deleted_at.is_(None)).order_by(Note.updated_at.desc()).all()
        matches = [
            n for n in notes
            if not keywords or any(k in n.title.lower() or k in n.content.lower() for k in keywords)
        ]
        if not matches:
            reply = "No matching notes found."
        elif "summarize" in low:
            summaries = []
            for n in matches[:5]:
                snippet = " ".join((n.content or "").splitlines()[:3])[:220] or "(Empty note)"
                summaries.append(f"• {n.title}: {snippet}")
            reply = f"Summary of {len(matches[:5])} matching note(s) (original notes unchanged):\n" + "\n".join(summaries)
        else:
            lines = "\n".join(f"- {n.title}: {n.content[:120]}" for n in matches[:8])
            reply = f"Found {len(matches)} note(s):\n{lines}"

    # 11. Smart fallback or optional external LLM with strict grounded context
    else:
        pending_count = db.query(Task).filter(Task.user_id == user.id, Task.deleted_at.is_(None), Task.status != "completed").count()
        hist_count = db.query(WorkHistory).filter(WorkHistory.user_id == user.id).count()
        provider = user_settings.ai_provider if user_settings else settings.AI_PROVIDER

        if provider in {"openai", "openai_compatible"} and settings.OPENAI_API_KEY:
            try:
                base_url = (user_settings.ai_custom_base_url if user_settings and user_settings.ai_custom_base_url else settings.OPENAI_BASE_URL).rstrip("/")
                async with httpx.AsyncClient(timeout=30.0) as client:
                    resp = await client.post(
                        f"{base_url}/chat/completions",
                        headers={"Authorization": f"Bearer {settings.OPENAI_API_KEY}"},
                        json={
                            "model": (user_settings.ai_model if user_settings else settings.OPENAI_MODEL),
                            "messages": [
                                {
                                    "role": "system",
                                    "content": (
                                        f"You are LifeOS AI Personal Assistant. User has {pending_count} pending tasks and "
                                        f"{hist_count} completed Work History records. Never invent saved tasks or reminders."
                                    ),
                                },
                                {"role": "user", "content": message},
                            ],
                        },
                    )
                    resp.raise_for_status()
                    reply = resp.json()["choices"][0]["message"]["content"]
            except Exception:
                reply = ""

        if not reply:
            reply = (
                f"I'm your LifeOS Personal Assistant. You currently have {pending_count} pending task(s) and "
                f"{hist_count} completed work record(s). Try commands like:\n"
                "- \"Remind me tomorrow at 7 AM to review notes\"\n"
                "- \"Remind me every 30 minutes to complete my assignment\"\n"
                "- \"Show today's pending activities\"\n"
                "- \"Break this project into 10 tasks\"\n"
                "- \"Create a seven-day revision plan\""
            )

    db.add(
        AIConversation(
            user_id=user.id,
            session_id=session_id,
            role="assistant",
            content=reply,
            actions_taken=actions_taken,
            pending_confirmation=pending_conf,
        )
    )
    db.commit()
    return {"reply": reply, "actions_taken": actions_taken, "pending_confirmation": pending_conf}
