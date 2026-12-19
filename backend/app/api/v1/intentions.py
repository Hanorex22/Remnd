"""Morning Daily Intention & Work Commitment API."""

import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.life import CalendarEvent, DailyIntention
from app.models.study import StudyTopic
from app.models.tasks import Task, WorkHistory
from app.models.user import User, UserSettings

router = APIRouter(prefix="/intentions", tags=["Morning Daily Intention"])


class IntentionSaveRequest(BaseModel):
    raw_text: str = Field(..., min_length=1)
    intention_date: Optional[str] = None


class IntentionTaskSuggestion(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: str = ""
    priority: str = "medium"
    estimated_minutes: int = Field(default=30, ge=5, le=480)
    due_date: Optional[str] = None


class ApproveIntentionTasksRequest(BaseModel):
    intention_date: Optional[str] = None
    tasks: List[IntentionTaskSuggestion] = Field(default_factory=list)


class IntentionGoalReviewItem(BaseModel):
    id: str
    status: str  # yes | partially | no


class IntentionReviewRequest(BaseModel):
    intention_date: Optional[str] = None
    items: List[IntentionGoalReviewItem] = Field(default_factory=list)


class IntentionCarryForwardRequest(BaseModel):
    intention_date: Optional[str] = None
    target_date: Optional[str] = None
    goal_ids: List[str] = Field(default_factory=list)


def _today_for_user(db: Session, user_id: str, override: Optional[str] = None) -> tuple[str, ZoneInfo]:
    uset = db.query(UserSettings).filter(UserSettings.user_id == user_id).first()
    try:
        tz = ZoneInfo(uset.timezone if uset else "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    return override or datetime.now(tz).strftime("%Y-%m-%d"), tz


def _parse_goals_from_text(raw_text: str) -> List[dict]:
    lines = []
    for raw in raw_text.splitlines():
        cleaned = re.sub(r"^([-*•]+|\d+[.)\]])\s*", "", raw.strip()).strip()
        if cleaned:
            lines.append(cleaned)
    if len(lines) == 1 and ("," in lines[0] or " and " in lines[0].lower()):
        parts = [p.strip(" .") for p in re.split(r",|\band\b", lines[0], flags=re.IGNORECASE) if p.strip(" .")]
        if len(parts) > 1:
            lines = parts
    return [
        {"id": str(uuid.uuid4()), "title": l[:250], "description": l, "status": "pending", "carried_forward": False, "task_id": None}
        for l in lines[:20]
    ]


@router.get("/today")
def get_today_intention(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_str, _ = _today_for_user(db, current_user.id, date)
    intention = (
        db.query(DailyIntention)
        .filter(DailyIntention.user_id == current_user.id, DailyIntention.intention_date == today_str)
        .first()
    )
    study_suggestions = (
        db.query(StudyTopic)
        .filter(
            StudyTopic.user_id == current_user.id,
            StudyTopic.deleted_at.is_(None),
            StudyTopic.scheduled_date == today_str,
            StudyTopic.is_completed == False,  # noqa: E712
        )
        .all()
    )
    return {
        "intention_date": today_str,
        "intention": intention,
        "study_suggestions": [{"id": s.id, "title": s.title, "minutes": s.estimated_minutes} for s in study_suggestions],
    }


@router.get("/history")
def list_intention_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return (
        db.query(DailyIntention)
        .filter(DailyIntention.user_id == current_user.id)
        .order_by(DailyIntention.intention_date.desc())
        .limit(60)
        .all()
    )


@router.post("/today")
def save_today_intention(
    payload: IntentionSaveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_str, _ = _today_for_user(db, current_user.id, payload.intention_date)
    intention = (
        db.query(DailyIntention)
        .filter(DailyIntention.user_id == current_user.id, DailyIntention.intention_date == today_str)
        .first()
    )
    parsed_goals = _parse_goals_from_text(payload.raw_text)
    if not intention:
        intention = DailyIntention(
            user_id=current_user.id,
            intention_date=today_str,
            raw_text=payload.raw_text.strip(),
            status="saved",
            goals=parsed_goals,
        )
        db.add(intention)
    else:
        intention.raw_text = payload.raw_text.strip()
        intention.status = "saved"
        # Preserve status of goals whose title didn't change
        old_by_title = {g["title"].lower(): g for g in (intention.goals or [])}
        merged = []
        for g in parsed_goals:
            prev = old_by_title.get(g["title"].lower())
            merged.append(prev if prev else g)
        intention.goals = merged

    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    if uset:
        uset.intention_answered_date = today_str

    now = datetime.now(timezone.utc)
    existing_wh = (
        db.query(WorkHistory)
        .filter(WorkHistory.user_id == current_user.id, WorkHistory.task_name == f"Morning Intention ({today_str})")
        .first()
    )
    if existing_wh:
        existing_wh.description = intention.raw_text
    else:
        db.add(
            WorkHistory(
                user_id=current_user.id,
                task_name=f"Morning Intention ({today_str})",
                description=intention.raw_text,
                category_name="Daily Intention",
                actual_completion_date=now,
                completion_time=now,
                time_spent_minutes=0,
                completion_status="saved",
                achievement_details=f"{len(intention.goals)} morning goal(s) committed",
            )
        )

    db.commit()
    db.refresh(intention)
    return intention


@router.post("/today/skip")
def skip_today_intention(
    date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_str, _ = _today_for_user(db, current_user.id, date)
    intention = (
        db.query(DailyIntention)
        .filter(DailyIntention.user_id == current_user.id, DailyIntention.intention_date == today_str)
        .first()
    )
    if not intention:
        intention = DailyIntention(user_id=current_user.id, intention_date=today_str, raw_text="", status="skipped", goals=[])
        db.add(intention)
    else:
        intention.status = "skipped"

    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    if uset:
        uset.intention_answered_date = today_str
    db.commit()
    return {"skipped": True, "intention_date": today_str}


@router.post("/today/convert-to-tasks")
def convert_intention_to_tasks(
    payload: IntentionSaveRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Parse intention text into task suggestions with duplicate detection (requires approval)."""
    today_str, _ = _today_for_user(db, current_user.id, payload.intention_date)
    parsed = _parse_goals_from_text(payload.raw_text)
    existing_titles = {
        t.title.strip().lower()
        for t in db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()
    }
    suggestions = []
    for g in parsed:
        clean = re.sub(r"^(today i need to|i want to|complete|finish)\s+", "", g["title"], flags=re.IGNORECASE).strip()
        clean = g["title"] if len(clean) < 3 else clean[0].upper() + clean[1:]
        suggestions.append(
            {
                "title": clean,
                "description": g["description"],
                "priority": "medium",
                "estimated_minutes": 45,
                "due_date": today_str,
                "already_exists": clean.lower() in existing_titles or g["title"].lower() in existing_titles,
            }
        )
    return {"suggestions": suggestions}


@router.post("/today/approve-tasks")
def approve_intention_tasks(
    payload: ApproveIntentionTasksRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_str, tz = _today_for_user(db, current_user.id, payload.intention_date)
    existing_titles = {
        t.title.strip().lower()
        for t in db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()
    }
    created = 0
    skipped_duplicates = []
    for item in payload.tasks:
        norm = item.title.strip().lower()
        if norm in existing_titles:
            skipped_duplicates.append(item.title)
            continue
        due_str = item.due_date or today_str
        due_dt = datetime.strptime(due_str, "%Y-%m-%d").replace(hour=17, tzinfo=tz).astimezone(timezone.utc)
        db.add(
            Task(
                user_id=current_user.id,
                title=item.title.strip(),
                description=item.description,
                priority=item.priority,
                estimated_minutes=item.estimated_minutes,
                due_date=due_dt,
            )
        )
        existing_titles.add(norm)
        created += 1
    db.commit()
    return {"created_count": created, "skipped_duplicates": skipped_duplicates}


@router.post("/today/review")
def review_today_intention(
    payload: IntentionReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_str, _ = _today_for_user(db, current_user.id, payload.intention_date)
    intention = (
        db.query(DailyIntention)
        .filter(DailyIntention.user_id == current_user.id, DailyIntention.intention_date == today_str)
        .first()
    )
    if not intention:
        raise HTTPException(status_code=404, detail="No intention found for this date")

    status_by_id = {it.id: it.status for it in payload.items}
    updated_goals = []
    completed = 0
    for g in intention.goals or []:
        new_st = status_by_id.get(g["id"], g.get("status", "pending"))
        if new_st == "yes":
            completed += 1
        updated_goals.append({**g, "status": new_st})
    intention.goals = updated_goals
    total = len(updated_goals)
    intention.completion_percentage = int(round((completed / total) * 100)) if total else 0
    db.commit()
    db.refresh(intention)
    return intention


@router.post("/today/carry-forward")
def carry_forward_intentions(
    payload: IntentionCarryForwardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today_str, tz = _today_for_user(db, current_user.id, payload.intention_date)
    intention = (
        db.query(DailyIntention)
        .filter(DailyIntention.user_id == current_user.id, DailyIntention.intention_date == today_str)
        .first()
    )
    if not intention:
        raise HTTPException(status_code=404, detail="No intention found for this date")

    target_date_str = payload.target_date or (datetime.strptime(today_str, "%Y-%m-%d").date() + timedelta(days=1)).strftime("%Y-%m-%d")
    target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()
    existing_titles = {
        t.title.strip().lower()
        for t in db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()
    }

    selected = set(payload.goal_ids)
    carried = 0
    updated_goals = []

    day_start = datetime.combine(target_date, datetime.min.time(), tzinfo=tz).astimezone(timezone.utc)
    day_end = day_start + timedelta(days=1)
    existing_events = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.user_id == current_user.id,
            CalendarEvent.deleted_at.is_(None),
            CalendarEvent.start_at < day_end,
            CalendarEvent.end_at > day_start,
        )
        .all()
    )
    busy_ranges = [(ev.start_at, ev.end_at) for ev in existing_events]

    def _find_free_slot(duration_min: int) -> datetime:
        for h in range(8, 21):
            for m in (0, 30):
                cand_start = (datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=h, minutes=m)).astimezone(timezone.utc)
                cand_end = cand_start + timedelta(minutes=duration_min)
                if not any(cand_start < b_end and cand_end > b_start for b_start, b_end in busy_ranges):
                    busy_ranges.append((cand_start, cand_end))
                    return cand_start
        return (datetime.combine(target_date, datetime.min.time(), tzinfo=tz) + timedelta(hours=9)).astimezone(timezone.utc)

    for g in intention.goals or []:
        if g["id"] in selected and not g.get("carried_forward"):
            if g["title"].strip().lower() not in existing_titles:
                start_utc = _find_free_slot(45)
                tk = Task(
                    user_id=current_user.id,
                    title=g["title"],
                    description=g.get("description", g["title"]),
                    due_date=start_utc,
                    estimated_minutes=45,
                )
                db.add(tk)
                db.flush()
                db.add(
                    CalendarEvent(
                        user_id=current_user.id,
                        task_id=tk.id,
                        title=g["title"],
                        category="personal",
                        color="#6366f1",
                        start_at=start_utc,
                        end_at=start_utc + timedelta(minutes=45),
                    )
                )
                g["task_id"] = tk.id
                existing_titles.add(g["title"].strip().lower())
            g["carried_forward"] = True
            carried += 1
        updated_goals.append(g)

    intention.goals = updated_goals
    db.commit()
    return {"carried_forward_count": carried, "target_date": target_date_str}
