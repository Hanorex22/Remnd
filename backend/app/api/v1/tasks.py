"""Smart To-Do Lists, Categories, Tasks, Subtasks, Attachments, and Eisenhower Matrix."""

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.tasks import Attachment, Subtask, Task, TaskCategory, TaskList, WorkHistory
from app.models.user import User
from app.schemas.tasks import (
    CategoryCreate,
    CategoryOut,
    SubtaskCreate,
    SubtaskOut,
    SubtaskUpdate,
    TaskCreate,
    TaskListCreate,
    TaskListOut,
    TaskListUpdate,
    TaskOut,
    TaskUpdate,
)
from app.services.reminder_engine import cancel_task_reminders

router = APIRouter(tags=["Tasks & Lists"])
settings = get_settings()


# --- Categories ---
@router.get("/categories", response_model=List[CategoryOut])
def list_categories(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(TaskCategory).filter(TaskCategory.user_id == current_user.id).order_by(TaskCategory.name.asc()).all()


@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(
    payload: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = TaskCategory(user_id=current_user.id, name=payload.name.strip(), color=payload.color, icon=payload.icon)
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


@router.delete("/categories/{category_id}")
def delete_category(
    category_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cat = db.query(TaskCategory).filter(TaskCategory.id == category_id, TaskCategory.user_id == current_user.id).first()
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found")
    if cat.is_default:
        raise HTTPException(status_code=400, detail="Default system categories cannot be deleted.")
    db.query(Task).filter(Task.category_id == cat.id, Task.user_id == current_user.id).update({"category_id": None})
    db.query(TaskList).filter(TaskList.category_id == cat.id, TaskList.user_id == current_user.id).update({"category_id": None})
    db.delete(cat)
    db.commit()
    return {"message": "Category deleted."}


# --- Task Lists (Unlimited) ---
@router.get("/lists", response_model=List[TaskListOut])
def get_lists(
    include_archived: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(TaskList).filter(TaskList.user_id == current_user.id, TaskList.deleted_at.is_(None))
    if not include_archived:
        q = q.filter(TaskList.is_archived == False)  # noqa: E712
    return q.order_by(TaskList.sort_order.asc(), TaskList.created_at.asc()).all()


@router.post("/lists", response_model=TaskListOut, status_code=201)
def create_list(
    payload: TaskListCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lst = TaskList(user_id=current_user.id, **payload.model_dump())
    db.add(lst)
    db.commit()
    db.refresh(lst)
    return lst


@router.patch("/lists/{list_id}", response_model=TaskListOut)
def update_list(
    list_id: str,
    payload: TaskListUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lst = db.query(TaskList).filter(TaskList.id == list_id, TaskList.user_id == current_user.id, TaskList.deleted_at.is_(None)).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(lst, k, v)
    db.commit()
    db.refresh(lst)
    return lst


@router.post("/lists/{list_id}/reset-checklist")
def reset_repeating_checklist(
    list_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lst = db.query(TaskList).filter(TaskList.id == list_id, TaskList.user_id == current_user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    tasks = db.query(Task).filter(Task.list_id == list_id, Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()
    for t in tasks:
        t.status = "not_started"
        t.completed_at = None
    db.commit()
    return {"message": f"Reset {len(tasks)} checklist item(s)."}


@router.delete("/lists/{list_id}")
def delete_list(
    list_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lst = db.query(TaskList).filter(TaskList.id == list_id, TaskList.user_id == current_user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    lst.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return {"message": "List archived to trash."}


# --- Tasks ---
def _record_task_completion_history(db: Session, task: Task, user_id: str, achievement_details: str = "") -> None:
    now = datetime.now(timezone.utc)
    cat_name = "General"
    if task.category_id:
        cat = db.query(TaskCategory).filter(TaskCategory.id == task.category_id).first()
        if cat:
            cat_name = cat.name
    entry = WorkHistory(
        user_id=user_id,
        task_id=task.id,
        study_topic_id=task.study_topic_id,
        task_name=task.title,
        description=task.description,
        category_name=cat_name,
        original_scheduled_date=task.due_date or task.start_date,
        actual_completion_date=now,
        start_time=task.start_date,
        completion_time=now,
        time_spent_minutes=task.actual_minutes or task.estimated_minutes,
        notes=task.notes,
        completion_status="completed",
        achievement_details=achievement_details or f"Completed task: {task.title}",
    )
    db.add(entry)


@router.get("/tasks")
def list_tasks(
    list_id: Optional[str] = None,
    category_id: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    search: Optional[str] = None,
    include_deleted: bool = False,
    templates_only: bool = False,
    sort_by: str = "created_at",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Task).filter(Task.user_id == current_user.id)
    if not include_deleted:
        q = q.filter(Task.deleted_at.is_(None))
    if templates_only:
        q = q.filter(Task.is_template == True)  # noqa: E712
    else:
        q = q.filter(Task.is_template == False)  # noqa: E712
    if list_id:
        q = q.filter(Task.list_id == list_id)
    if category_id:
        q = q.filter(Task.category_id == category_id)
    if status:
        q = q.filter(Task.status == status)
    if priority:
        q = q.filter(Task.priority == priority)
    if search:
        pattern = f"%{search.strip()}%"
        q = q.filter(or_(Task.title.ilike(pattern), Task.description.ilike(pattern), Task.notes.ilike(pattern)))

    total = q.count()
    if sort_by == "due_date":
        q = q.order_by(Task.due_date.asc(), Task.created_at.desc())
    elif sort_by == "priority":
        q = q.order_by(Task.priority.desc(), Task.created_at.desc())
    else:
        q = q.order_by(Task.created_at.desc())

    items = q.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "items": [TaskOut.model_validate(t) for t in items],
    }


@router.get("/tasks/eisenhower")
def eisenhower_matrix(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    tasks = (
        db.query(Task)
        .filter(Task.user_id == current_user.id, Task.deleted_at.is_(None), Task.status != "completed", Task.status != "cancelled")
        .all()
    )
    quads = {"do_first": [], "schedule": [], "delegate": [], "eliminate": []}
    for t in tasks:
        urgent = t.is_urgent or t.priority == "urgent"
        important = t.is_important or t.priority in {"high", "urgent"}
        out = TaskOut.model_validate(t)
        if urgent and important:
            quads["do_first"].append(out)
        elif not urgent and important:
            quads["schedule"].append(out)
        elif urgent and not important:
            quads["delegate"].append(out)
        else:
            quads["eliminate"].append(out)
    return quads


@router.post("/tasks", response_model=TaskOut, status_code=201)
def create_task(
    payload: TaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.model_dump(exclude={"subtasks"})
    task = Task(user_id=current_user.id, **data)
    if task.status == "completed":
        task.completed_at = datetime.now(timezone.utc)
    db.add(task)
    db.flush()

    for idx, st_title in enumerate(payload.subtasks):
        if st_title.strip():
            db.add(Subtask(task_id=task.id, user_id=current_user.id, title=st_title.strip(), position=idx))

    if task.status == "completed":
        _record_task_completion_history(db, task, current_user.id)

    current_user.sync_version += 1
    db.commit()
    db.refresh(task)
    return task


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(
    task_id: str,
    payload: TaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    prev_status = task.status
    updates = payload.model_dump(exclude_unset=True, exclude={"achievement_details"})
    for k, v in updates.items():
        setattr(task, k, v)

    if task.status == "completed" and prev_status != "completed":
        task.completed_at = datetime.now(timezone.utc)
        _record_task_completion_history(db, task, current_user.id, payload.achievement_details or "")
        cancel_task_reminders(db, task.id, current_user.id)
    elif task.status != "completed" and prev_status == "completed":
        # Reopening does NOT erase previous WorkHistory records
        task.completed_at = None

    current_user.sync_version += 1
    db.commit()
    db.refresh(task)
    return task


@router.post("/tasks/{task_id}/duplicate", response_model=TaskOut, status_code=201)
def duplicate_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orig = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not orig:
        raise HTTPException(status_code=404, detail="Task not found")
    dup = Task(
        user_id=current_user.id,
        list_id=orig.list_id,
        category_id=orig.category_id,
        title=f"{orig.title} (Copy)",
        description=orig.description,
        notes=orig.notes,
        status="not_started",
        priority=orig.priority,
        is_urgent=orig.is_urgent,
        is_important=orig.is_important,
        energy_level=orig.energy_level,
        tags=list(orig.tags or []),
        start_date=orig.start_date,
        due_date=orig.due_date,
        estimated_minutes=orig.estimated_minutes,
    )
    db.add(dup)
    db.flush()
    for st in orig.subtasks:
        db.add(Subtask(task_id=dup.id, user_id=current_user.id, title=st.title, position=st.position))
    db.commit()
    db.refresh(dup)
    return dup


@router.delete("/tasks/{task_id}")
def soft_delete_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.models.life import CalendarEvent

    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    now = datetime.now(timezone.utc)
    task.deleted_at = now
    cancel_task_reminders(db, task.id, current_user.id)
    db.query(CalendarEvent).filter(
        CalendarEvent.user_id == current_user.id,
        CalendarEvent.task_id == task.id,
        CalendarEvent.deleted_at.is_(None),
        CalendarEvent.start_at >= now,
    ).update({"deleted_at": now}, synchronize_session=False)
    current_user.sync_version += 1
    db.commit()
    return {"message": "Task moved to Recycle Bin.", "id": task.id}


@router.post("/tasks/{task_id}/restore", response_model=TaskOut)
def restore_task(
    task_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    task.deleted_at = None
    current_user.sync_version += 1
    db.commit()
    db.refresh(task)
    return task


# --- Subtasks ---
@router.post("/tasks/{task_id}/subtasks", response_model=SubtaskOut, status_code=201)
def add_subtask(
    task_id: str,
    payload: SubtaskCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    st = Subtask(task_id=task.id, user_id=current_user.id, title=payload.title.strip(), position=len(task.subtasks))
    db.add(st)
    db.commit()
    db.refresh(st)
    return st


@router.delete("/subtasks/{subtask_id}")
def delete_subtask(
    subtask_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = db.query(Subtask).filter(Subtask.id == subtask_id, Subtask.user_id == current_user.id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Subtask not found")
    db.delete(st)
    db.commit()
    return {"message": "Subtask deleted."}


@router.patch("/subtasks/{subtask_id}", response_model=SubtaskOut)
def update_subtask(
    subtask_id: str,
    payload: SubtaskUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = db.query(Subtask).filter(Subtask.id == subtask_id, Subtask.user_id == current_user.id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Subtask not found")
    if payload.title is not None:
        st.title = payload.title.strip()
    if payload.is_completed is not None:
        st.is_completed = payload.is_completed
        st.completed_at = datetime.now(timezone.utc) if payload.is_completed else None
    db.commit()
    db.refresh(st)
    return st


@router.delete("/subtasks/{subtask_id}")
def delete_subtask(
    subtask_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    st = db.query(Subtask).filter(Subtask.id == subtask_id, Subtask.user_id == current_user.id).first()
    if not st:
        raise HTTPException(status_code=404, detail="Subtask not found")
    db.delete(st)
    db.commit()
    return {"message": "Subtask deleted."}


# --- Secure Attachments ---
@router.post("/tasks/{task_id}/attachments")
async def upload_task_attachment(
    task_id: str,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    raw = await file.read()
    max_bytes = settings.LIFEOS_MAX_UPLOAD_MB * 1024 * 1024
    if len(raw) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.LIFEOS_MAX_UPLOAD_MB}MB limit")

    user_dir = Path(settings.LIFEOS_UPLOAD_DIR) / current_user.id
    user_dir.mkdir(parents=True, exist_ok=True)
    safe_name = os.path.basename(file.filename or "attachment.bin").replace("..", "")
    dest = user_dir / f"{uuid.uuid4()}_{safe_name}"
    dest.write_bytes(raw)

    att = Attachment(
        user_id=current_user.id,
        task_id=task.id,
        file_name=safe_name,
        mime_type=file.content_type or "application/octet-stream",
        size_bytes=len(raw),
        storage_path=str(dest),
    )
    db.add(att)
    db.commit()
    db.refresh(att)
    return {"id": att.id, "file_name": att.file_name, "size_bytes": att.size_bytes, "mime_type": att.mime_type}


@router.get("/attachments/{attachment_id}")
def download_attachment(
    attachment_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    att = db.query(Attachment).filter(Attachment.id == attachment_id, Attachment.user_id == current_user.id).first()
    if not att or not Path(att.storage_path).exists():
        raise HTTPException(status_code=404, detail="Attachment not found")
    return FileResponse(att.storage_path, filename=att.file_name, media_type=att.mime_type)
