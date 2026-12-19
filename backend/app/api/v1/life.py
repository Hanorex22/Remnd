"""Calendar, Habits & Goals, Pomodoro Focus Mode, Notes, AI Chat, Smart Scheduler, Reports & Search."""

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.life import AIConversation, CalendarEvent, FocusSession, Goal, Habit, HabitLog
from app.models.reminders import Reminder
from app.models.study import StudyPlan, StudyTopic
from app.models.tasks import Note, Task, WorkHistory
from app.models.user import User, UserSettings
from app.schemas.life import (
    AIChatRequest,
    CalendarEventCreate,
    CalendarEventOut,
    CalendarEventUpdate,
    FocusSessionFinish,
    FocusSessionOut,
    FocusSessionStart,
    GoalCreate,
    GoalOut,
    GoalUpdate,
    HabitCreate,
    HabitLogCreate,
    HabitOut,
    HabitUpdate,
)
from app.schemas.tasks import NoteCreate, NoteOut, NoteUpdate
from app.services.assistant_service import (
    detect_calendar_conflicts,
    generate_smart_schedule_recommendations,
    handle_assistant_message,
    parse_natural_language_task,
)

router = APIRouter(tags=["Calendar, Habits, Focus, Notes, AI & Reports"])

MOTIVATIONS = [
    "Small consistent steps compound into extraordinary mastery.",
    "Protect your focus blocks like appointments with your future self.",
    "Progress over perfection—finish the next meaningful block.",
    "Clarity comes from action. Pick the highest-leverage task and begin.",
]


# --- Calendar & Conflict Detection ---
@router.get("/calendar/events")
def list_calendar_events(
    start: Optional[datetime] = None,
    end: Optional[datetime] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(CalendarEvent).filter(CalendarEvent.user_id == current_user.id, CalendarEvent.deleted_at.is_(None))
    if start:
        q = q.filter(CalendarEvent.end_at >= start)
    if end:
        q = q.filter(CalendarEvent.start_at <= end)
    events = q.order_by(CalendarEvent.start_at.asc()).all()

    # Also include study topics, tasks with due dates, reminders, and completed history for unified calendar
    study_topics = db.query(StudyTopic).filter(
        StudyTopic.user_id == current_user.id,
        StudyTopic.deleted_at.is_(None),
        StudyTopic.scheduled_date.isnot(None),
    ).all()
    tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None), Task.due_date.isnot(None)).all()
    reminders = db.query(Reminder).filter(Reminder.user_id == current_user.id, Reminder.deleted_at.is_(None)).all()

    return {
        "events": [CalendarEventOut.model_validate(e) for e in events],
        "study_sessions": [
            {
                "id": s.id,
                "title": s.title,
                "date": s.scheduled_date,
                "start_time": s.scheduled_start_time or "08:00",
                "minutes": s.estimated_minutes,
                "is_completed": s.is_completed,
                "category": "study",
            }
            for s in study_topics
        ],
        "task_deadlines": [
            {
                "id": t.id,
                "title": t.title,
                "due_date": t.due_date.isoformat() if t.due_date else None,
                "status": t.status,
                "priority": t.priority,
                "category": "completed" if t.status == "completed" else "deadline",
            }
            for t in tasks
        ],
        "reminders": [
            {
                "id": r.id,
                "title": r.title,
                "date": r.reminder_date,
                "time": r.exact_time,
                "is_active": r.is_active,
                "category": "reminder",
            }
            for r in reminders
        ],
    }


@router.post("/calendar/events")
def create_calendar_event(
    payload: CalendarEventCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.end_at <= payload.start_at:
        raise HTTPException(status_code=400, detail="End time must be after start time.")
    conflict_info = detect_calendar_conflicts(db, current_user.id, payload.start_at, payload.end_at)
    ev = CalendarEvent(user_id=current_user.id, **payload.model_dump())
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {"event": CalendarEventOut.model_validate(ev), "conflict_check": conflict_info}


@router.patch("/calendar/events/{event_id}")
def update_calendar_event(
    event_id: str,
    payload: CalendarEventUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(CalendarEvent).filter(CalendarEvent.id == event_id, CalendarEvent.user_id == current_user.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Calendar event not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(ev, k, v)
    conflict_info = detect_calendar_conflicts(db, current_user.id, ev.start_at, ev.end_at, exclude_event_id=ev.id)
    db.commit()
    db.refresh(ev)
    return {"event": CalendarEventOut.model_validate(ev), "conflict_check": conflict_info}


@router.post("/calendar/check-conflicts")
def check_conflicts_endpoint(
    start_at: datetime,
    end_at: datetime,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return detect_calendar_conflicts(db, current_user.id, start_at, end_at)


@router.delete("/calendar/events/{event_id}")
def delete_calendar_event(
    event_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = db.query(CalendarEvent).filter(CalendarEvent.id == event_id, CalendarEvent.user_id == current_user.id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Event not found")
    ev.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Event deleted"}


# --- Habits & Goals ---
@router.get("/habits")
def list_habits(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habits = db.query(Habit).filter(Habit.user_id == current_user.id, Habit.deleted_at.is_(None)).order_by(Habit.created_at.asc()).all()
    logs = db.query(HabitLog).filter(HabitLog.user_id == current_user.id).order_by(HabitLog.log_date.desc()).all()
    logs_by_habit: Dict[str, List[str]] = {}
    for lg in logs:
        if lg.completed:
            logs_by_habit.setdefault(lg.habit_id, []).append(lg.log_date)
    return [
        {**HabitOut.model_validate(h).model_dump(), "completed_dates": logs_by_habit.get(h.id, [])}
        for h in habits
    ]


@router.post("/habits", response_model=HabitOut, status_code=201)
def create_habit(payload: HabitCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = Habit(user_id=current_user.id, **payload.model_dump())
    db.add(habit)
    db.commit()
    db.refresh(habit)
    return habit


@router.patch("/habits/{habit_id}", response_model=HabitOut)
def update_habit(habit_id: str, payload: HabitUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = db.query(Habit).filter(Habit.id == habit_id, Habit.user_id == current_user.id).first()
    if not habit:
        raise HTTPException(status_code=404, detail="Habit not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(habit, k, v)
    db.commit()
    db.refresh(habit)
    return habit


@router.post("/habits/{habit_id}/log")
def log_habit(habit_id: str, payload: HabitLogCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = db.query(Habit).filter(Habit.id == habit_id, Habit.user_id == current_user.id).first()
    if not habit:
        raise HTTPException(status_code=404, detail="Habit not found")

    existing = db.query(HabitLog).filter(HabitLog.habit_id == habit.id, HabitLog.log_date == payload.log_date).first()
    if existing:
        existing.completed = payload.completed
        existing.count = payload.count
        existing.notes = payload.notes
    else:
        db.add(HabitLog(habit_id=habit.id, user_id=current_user.id, **payload.model_dump()))

    db.flush()
    # Recompute consecutive streak
    completed_dates = sorted(
        {l.log_date for l in db.query(HabitLog).filter(HabitLog.habit_id == habit.id, HabitLog.completed == True).all()},  # noqa: E712
        reverse=True,
    )
    streak = 0
    if completed_dates:
        cur = datetime.strptime(completed_dates[0], "%Y-%m-%d").date()
        for d_str in completed_dates:
            d = datetime.strptime(d_str, "%Y-%m-%d").date()
            if d == cur:
                streak += 1
                cur -= timedelta(days=1)
            else:
                break
    habit.current_streak = streak
    habit.best_streak = max(habit.best_streak, streak)
    db.commit()
    return {"habit_id": habit.id, "current_streak": habit.current_streak, "best_streak": habit.best_streak}


@router.delete("/habits/{habit_id}")
def delete_habit(habit_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    habit = db.query(Habit).filter(Habit.id == habit_id, Habit.user_id == current_user.id).first()
    if not habit:
        raise HTTPException(status_code=404, detail="Habit not found")
    habit.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Habit deleted"}


@router.get("/goals", response_model=List[GoalOut])
def list_goals(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Goal).filter(Goal.user_id == current_user.id, Goal.deleted_at.is_(None)).order_by(Goal.created_at.desc()).all()


@router.post("/goals", response_model=GoalOut, status_code=201)
def create_goal(payload: GoalCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = Goal(user_id=current_user.id, **payload.model_dump())
    db.add(goal)
    db.commit()
    db.refresh(goal)
    return goal


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    goal.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Goal moved to Recycle Bin."}


@router.patch("/goals/{goal_id}", response_model=GoalOut)
def update_goal(goal_id: str, payload: GoalUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(goal, k, v)
    db.commit()
    db.refresh(goal)
    return goal


@router.delete("/goals/{goal_id}")
def delete_goal(goal_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    goal = db.query(Goal).filter(Goal.id == goal_id, Goal.user_id == current_user.id).first()
    if not goal:
        raise HTTPException(status_code=404, detail="Goal not found")
    goal.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Goal moved to Recycle Bin."}


# --- Pomodoro & Focus Mode ---
@router.get("/focus/sessions", response_model=List[FocusSessionOut])
def list_focus_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(FocusSession).filter(FocusSession.user_id == current_user.id).order_by(FocusSession.started_at.desc()).limit(100).all()


@router.post("/focus/start", response_model=FocusSessionOut, status_code=201)
def start_focus_session(payload: FocusSessionStart, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    fs = FocusSession(
        user_id=current_user.id,
        task_id=payload.task_id,
        study_topic_id=payload.study_topic_id,
        session_type=payload.session_type,
        planned_minutes=payload.planned_minutes,
        started_at=datetime.now(timezone.utc),
        status="active",
        notes=payload.notes,
    )
    db.add(fs)
    db.commit()
    db.refresh(fs)
    return fs


@router.post("/focus/{session_id}/finish", response_model=FocusSessionOut)
def finish_focus_session(
    session_id: str,
    payload: FocusSessionFinish,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    fs = db.query(FocusSession).filter(FocusSession.id == session_id, FocusSession.user_id == current_user.id).first()
    if not fs:
        raise HTTPException(status_code=404, detail="Focus session not found")
    now = datetime.now(timezone.utc)
    fs.ended_at = now
    fs.status = payload.status
    fs.actual_minutes = payload.actual_minutes if payload.actual_minutes is not None else fs.planned_minutes
    if payload.notes is not None:
        fs.notes = payload.notes

    if fs.status == "completed" and fs.session_type == "focus":
        linked_title = "Pomodoro Focus Session"
        if fs.study_topic_id:
            tp = db.query(StudyTopic).filter(StudyTopic.id == fs.study_topic_id).first()
            if tp:
                linked_title = f"Focus: {tp.title}"
                tp.actual_minutes += fs.actual_minutes
        elif fs.task_id:
            tk = db.query(Task).filter(Task.id == fs.task_id).first()
            if tk:
                linked_title = f"Focus: {tk.title}"
                tk.actual_minutes += fs.actual_minutes

        db.add(
            WorkHistory(
                user_id=current_user.id,
                task_id=fs.task_id,
                study_topic_id=fs.study_topic_id,
                focus_session_id=fs.id,
                task_name=linked_title,
                description=f"{fs.planned_minutes}m focus block",
                category_name="Focus Mode",
                actual_completion_date=now,
                start_time=fs.started_at,
                completion_time=now,
                time_spent_minutes=fs.actual_minutes,
                notes=fs.notes,
                completion_status="completed",
                achievement_details=f"Completed {fs.actual_minutes}m deep work session",
            )
        )

    db.commit()
    db.refresh(fs)
    return fs


# --- Notes & Saved Work ---
@router.get("/notes", response_model=List[NoteOut])
def list_notes(search: Optional[str] = None, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(Note).filter(Note.user_id == current_user.id, Note.deleted_at.is_(None))
    if search:
        pat = f"%{search.strip()}%"
        q = q.filter(or_(Note.title.ilike(pat), Note.content.ilike(pat)))
    return q.order_by(Note.is_pinned.desc(), Note.updated_at.desc()).all()


@router.post("/notes", response_model=NoteOut, status_code=201)
def create_note(payload: NoteCreate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = Note(user_id=current_user.id, **payload.model_dump())
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


@router.patch("/notes/{note_id}", response_model=NoteOut)
def update_note(note_id: str, payload: NoteUpdate, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(note, k, v)
    db.commit()
    db.refresh(note)
    return note


@router.delete("/notes/{note_id}")
def delete_note(note_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    note = db.query(Note).filter(Note.id == note_id, Note.user_id == current_user.id).first()
    if not note:
        raise HTTPException(status_code=404, detail="Note not found")
    note.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "Note deleted"}


# --- AI Personal Assistant, Natural Language Parser & Smart Scheduler ---
@router.get("/assistant/sessions")
def list_assistant_sessions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(AIConversation)
        .filter(AIConversation.user_id == current_user.id)
        .order_by(AIConversation.created_at.desc())
        .limit(300)
        .all()
    )
    sessions: dict[str, dict] = {}
    for r in rows:
        if r.session_id not in sessions:
            sessions[r.session_id] = {
                "session_id": r.session_id,
                "preview": r.content[:80],
                "updated_at": r.created_at,
                "message_count": 0,
            }
        sessions[r.session_id]["message_count"] += 1
    return list(sessions.values())


@router.get("/assistant/history")
def get_chat_history(
    session_id: str = "default",
    search: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(AIConversation).filter(AIConversation.user_id == current_user.id)
    if search and search.strip():
        pat = f"%{search.strip()}%"
        q = q.filter(AIConversation.content.ilike(pat))
    else:
        q = q.filter(AIConversation.session_id == session_id)
    msgs = q.order_by(AIConversation.created_at.asc()).limit(100).all()
    return [
        {
            "id": m.id,
            "session_id": m.session_id,
            "role": m.role,
            "content": m.content,
            "actions_taken": m.actions_taken,
            "pending_confirmation": m.pending_confirmation,
            "created_at": m.created_at,
        }
        for m in msgs
    ]


@router.post("/assistant/regenerate")
async def regenerate_last_response(
    session_id: str = "default",
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msgs = (
        db.query(AIConversation)
        .filter(AIConversation.user_id == current_user.id, AIConversation.session_id == session_id)
        .order_by(AIConversation.created_at.desc())
        .limit(4)
        .all()
    )
    last_user = next((m for m in msgs if m.role == "user"), None)
    if not last_user:
        raise HTTPException(status_code=404, detail="No previous user message found to regenerate")
    if msgs and msgs[0].role == "assistant":
        db.delete(msgs[0])
        db.commit()
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return await handle_assistant_message(db, current_user, uset, session_id, last_user.content, None)


@router.get("/assistant/actions")
def list_assistant_actions(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(AIConversation)
        .filter(AIConversation.user_id == current_user.id, AIConversation.role == "assistant")
        .order_by(AIConversation.created_at.desc())
        .limit(100)
        .all()
    )
    out = []
    for r in rows:
        for act in r.actions_taken or []:
            out.append(
                {
                    "id": r.id,
                    "session_id": r.session_id,
                    "action": act,
                    "created_at": r.created_at,
                }
            )
    return out


@router.post("/assistant/chat")
async def chat_with_assistant(
    payload: AIChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return await handle_assistant_message(db, current_user, uset, payload.session_id, payload.message, payload.confirm_action_id)


@router.post("/assistant/parse-nl")
def parse_nl_endpoint(
    text: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return parse_natural_language_task(text, uset.timezone if uset else "UTC")


@router.get("/scheduler/recommendations")
def smart_scheduler_endpoint(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    return generate_smart_schedule_recommendations(db, current_user, uset)


# --- Reports, Analytics, Smart Search & Multi-Device Sync ---
@router.get("/reports/analytics")
def analytics_report(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    week_ago = now - timedelta(days=7)
    month_ago = now - timedelta(days=30)

    total_tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).count()
    completed_tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None), Task.status == "completed").count()
    weekly_history = db.query(WorkHistory).filter(WorkHistory.user_id == current_user.id, WorkHistory.completion_time >= week_ago).all()
    monthly_history = db.query(WorkHistory).filter(WorkHistory.user_id == current_user.id, WorkHistory.completion_time >= month_ago).all()

    study_topics = db.query(StudyTopic).filter(StudyTopic.user_id == current_user.id, StudyTopic.deleted_at.is_(None)).all()
    completed_topics = sum(1 for t in study_topics if t.is_completed)
    focus_sessions = db.query(FocusSession).filter(FocusSession.user_id == current_user.id, FocusSession.status == "completed").all()
    habits = db.query(Habit).filter(Habit.user_id == current_user.id, Habit.deleted_at.is_(None)).all()

    total_focus_mins = sum(f.actual_minutes for f in focus_sessions)
    task_rate = int(round((completed_tasks / total_tasks) * 100)) if total_tasks else 0
    study_rate = int(round((completed_topics / len(study_topics)) * 100)) if study_topics else 0
    avg_streak = int(round(sum(h.current_streak for h in habits) / len(habits))) if habits else 0
    productivity_score = min(100, int(0.45 * task_rate + 0.35 * study_rate + min(20, len(weekly_history) * 2 + avg_streak * 2)))

    category_breakdown: Dict[str, int] = {}
    for wh in monthly_history:
        category_breakdown[wh.category_name] = category_breakdown.get(wh.category_name, 0) + max(1, wh.time_spent_minutes)

    motivation_idx = now.timetuple().tm_yday % len(MOTIVATIONS)

    return {
        "productivity_score": productivity_score,
        "daily_motivation": MOTIVATIONS[motivation_idx],
        "tasks": {"total": total_tasks, "completed": completed_tasks, "completion_rate": task_rate},
        "study": {"total_topics": len(study_topics), "completed_topics": completed_topics, "completion_rate": study_rate},
        "focus": {"sessions": len(focus_sessions), "total_minutes": total_focus_mins},
        "weekly_completed_count": len(weekly_history),
        "monthly_completed_count": len(monthly_history),
        "category_minutes_30d": category_breakdown,
        "weekly_ai_report": (
            f"Over the last 7 days you completed {len(weekly_history)} logged activities and {len(focus_sessions)} focus sessions "
            f"({total_focus_mins} total focus minutes). Your task completion rate is {task_rate}%."
        ),
        "monthly_ai_report": (
            f"30-day total: {len(monthly_history)} completed work items across {len(category_breakdown)} categories. "
            f"Study curriculum completion stands at {study_rate}% ({completed_topics}/{len(study_topics)} topics)."
        ),
    }


@router.get("/search")
def smart_search(q: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    pat = f"%{q.strip()}%"
    tasks = db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None), or_(Task.title.ilike(pat), Task.description.ilike(pat))).limit(15).all()
    notes = db.query(Note).filter(Note.user_id == current_user.id, Note.deleted_at.is_(None), or_(Note.title.ilike(pat), Note.content.ilike(pat))).limit(15).all()
    topics = db.query(StudyTopic).filter(StudyTopic.user_id == current_user.id, StudyTopic.deleted_at.is_(None), StudyTopic.title.ilike(pat)).limit(15).all()
    history = db.query(WorkHistory).filter(WorkHistory.user_id == current_user.id, WorkHistory.task_name.ilike(pat)).limit(15).all()

    return {
        "tasks": [{"id": t.id, "title": t.title, "status": t.status} for t in tasks],
        "notes": [{"id": n.id, "title": n.title} for n in notes],
        "study_topics": [{"id": s.id, "title": s.title, "scheduled_date": s.scheduled_date} for s in topics],
        "work_history": [{"id": w.id, "task_name": w.task_name, "completion_time": w.completion_time.isoformat()} for w in history],
    }


@router.get("/sync/status")
def sync_status(current_user: User = Depends(get_current_user)):
    return {"user_id": current_user.id, "sync_version": current_user.sync_version, "server_time": datetime.now(timezone.utc).isoformat()}
