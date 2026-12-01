"""Permanent Work History endpoints: timeline, filters, CSV/JSON export, and reopen-safe handling."""

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.tasks import Task, WorkHistory
from app.models.user import User
from app.schemas.tasks import TaskOut, WorkHistoryOut

router = APIRouter(prefix="/work-history", tags=["Work History"])


@router.get("", response_model=List[WorkHistoryOut])
def list_work_history(
    period: str = "all",  # daily | weekly | monthly | all
    category: Optional[str] = None,
    search: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    limit: int = 200,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(WorkHistory).filter(WorkHistory.user_id == current_user.id)
    now = datetime.now(timezone.utc)
    if period == "daily":
        q = q.filter(WorkHistory.actual_completion_date >= now - timedelta(days=1))
    elif period == "weekly":
        q = q.filter(WorkHistory.actual_completion_date >= now - timedelta(days=7))
    elif period == "monthly":
        q = q.filter(WorkHistory.actual_completion_date >= now - timedelta(days=30))

    if category:
        q = q.filter(WorkHistory.category_name.ilike(f"%{category.strip()}%"))
    if search:
        pat = f"%{search.strip()}%"
        q = q.filter(
            or_(
                WorkHistory.task_name.ilike(pat),
                WorkHistory.description.ilike(pat),
                WorkHistory.notes.ilike(pat),
                WorkHistory.achievement_details.ilike(pat),
            )
        )
    if date_from:
        dt_from = datetime.strptime(date_from, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        q = q.filter(WorkHistory.actual_completion_date >= dt_from)
    if date_to:
        dt_to = datetime.strptime(date_to, "%Y-%m-%d").replace(hour=23, minute=59, second=59, tzinfo=timezone.utc)
        q = q.filter(WorkHistory.actual_completion_date <= dt_to)

    return q.order_by(WorkHistory.completion_time.desc()).limit(min(500, limit)).all()


@router.post("/reopen/{task_id}", response_model=TaskOut)
def reopen_completed_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Reopen a completed task WITHOUT deleting or modifying its previous WorkHistory records."""
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.status = "in_progress"
    task.completed_at = None
    db.commit()
    db.refresh(task)
    return task


@router.get("/export/csv")
def export_work_history_csv(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(WorkHistory)
        .filter(WorkHistory.user_id == current_user.id)
        .order_by(WorkHistory.completion_time.desc())
        .all()
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Task Name", "Category", "Completion Date", "Time Spent (min)", "Status", "Notes", "Achievement"])
    for r in rows:
        writer.writerow([
            r.task_name,
            r.category_name,
            r.actual_completion_date.isoformat(),
            r.time_spent_minutes,
            r.completion_status,
            r.notes,
            r.achievement_details,
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="lifeos_work_history.csv"'},
    )
