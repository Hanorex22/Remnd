"""Study Planner & AI Study Breakdown Engine endpoints."""

import json
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.study import StudyPlan, StudySubject, StudyTopic
from app.models.tasks import WorkHistory
from app.models.user import User, UserSettings
from app.schemas.study import StudyPlanCreate, StudyPlanOut, StudyPlanReschedule, StudyTopicOut, StudyTopicUpdate
from app.services.study_engine import (
    export_study_plan_ics,
    export_study_plan_pdf,
    extract_text_from_upload,
    process_and_generate_study_plan,
    schedule_topics_into_calendar,
)
from app.services.resource_engine import generate_resources_for_study_plan

router = APIRouter(prefix="/study", tags=["Study Planner & AI Engine"])
settings = get_settings()


@router.get("/plans", response_model=List[StudyPlanOut])
def list_study_plans(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plans = (
        db.query(StudyPlan)
        .filter(StudyPlan.user_id == current_user.id, StudyPlan.deleted_at.is_(None))
        .order_by(StudyPlan.created_at.desc())
        .all()
    )
    for p in plans:
        p.subjects = [s for s in p.subjects if s.deleted_at is None]
        for s in p.subjects:
            s.topics = [t for t in s.topics if t.deleted_at is None]
    return plans


@router.get("/plans/{plan_id}", response_model=StudyPlanOut)
def get_study_plan(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id, StudyPlan.deleted_at.is_(None)).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")
    plan.subjects = [s for s in plan.subjects if s.deleted_at is None]
    for s in plan.subjects:
        s.topics = [t for t in s.topics if t.deleted_at is None]
    return plan


@router.post("/plans", response_model=StudyPlanOut, status_code=201)
async def create_study_plan(
    payload: StudyPlanCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    lines = payload.raw_content.splitlines()
    plan = StudyPlan(
        user_id=current_user.id,
        title=payload.title.strip(),
        description=payload.description,
        source_type=payload.source_type,
        source_filename=payload.source_filename,
        raw_content=payload.raw_content,
        line_count=len(lines),
        start_date=payload.start_date,
        target_completion_date=payload.target_completion_date,
        available_hours_per_day=payload.available_hours_per_day,
        study_days=payload.study_days,
        preferred_study_times=payload.preferred_study_times,
        break_duration_minutes=payload.break_duration_minutes,
        weekly_revision_days=payload.weekly_revision_days,
        exam_dates=payload.exam_dates,
        priority_subjects=payload.priority_subjects,
        daily_task_limit=payload.daily_task_limit,
    )
    db.add(plan)
    db.flush()
    await process_and_generate_study_plan(db, plan, uset)
    generate_resources_for_study_plan(db, plan, verify_live=False, max_topics=30)
    return plan


@router.post("/plans/upload", response_model=StudyPlanOut, status_code=201)
async def upload_study_plan_file(
    title: str = Form(...),
    start_date: str = Form(...),
    available_hours_per_day: float = Form(3.0),
    daily_task_limit: int = Form(5),
    study_days_json: str = Form("[0,1,2,3,4,5,6]"),
    weekly_revision_days_json: str = Form("[6]"),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    raw_bytes = await file.read()
    max_bytes = settings.LIFEOS_MAX_UPLOAD_MB * 1024 * 1024
    if len(raw_bytes) > max_bytes:
        raise HTTPException(status_code=413, detail=f"File exceeds {settings.LIFEOS_MAX_UPLOAD_MB}MB limit")
    try:
        extracted_text, source_type = extract_text_from_upload(file.filename or "study.txt", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not extracted_text.strip():
        raise HTTPException(status_code=400, detail="Uploaded file contains no readable text.")

    uset = db.query(UserSettings).filter(UserSettings.user_id == current_user.id).first()
    plan = StudyPlan(
        user_id=current_user.id,
        title=title.strip(),
        source_type=source_type,
        source_filename=file.filename,
        raw_content=extracted_text,
        line_count=len(extracted_text.splitlines()),
        start_date=start_date,
        available_hours_per_day=available_hours_per_day,
        study_days=json.loads(study_days_json),
        weekly_revision_days=json.loads(weekly_revision_days_json),
        daily_task_limit=daily_task_limit,
    )
    db.add(plan)
    db.flush()
    await process_and_generate_study_plan(db, plan, uset)
    generate_resources_for_study_plan(db, plan, verify_live=False, max_topics=30)
    return plan


@router.post("/plans/{plan_id}/reschedule", response_model=StudyPlanOut)
def reschedule_study_plan(
    plan_id: str,
    payload: StudyPlanReschedule,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Regenerate calendar dates for incomplete topics without overwriting raw_content."""
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id, StudyPlan.deleted_at.is_(None)).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")

    for k, v in payload.model_dump(exclude_unset=True, exclude={"preserve_completed"}).items():
        setattr(plan, k, v)

    topics = (
        db.query(StudyTopic)
        .filter(StudyTopic.study_plan_id == plan.id, StudyTopic.user_id == current_user.id)
        .order_by(StudyTopic.position.asc())
        .all()
    )
    schedule_topics_into_calendar(plan, topics)
    db.commit()
    db.refresh(plan)
    return plan


@router.patch("/topics/{topic_id}", response_model=StudyTopicOut)
def update_study_topic(
    topic_id: str,
    payload: StudyTopicUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    topic = db.query(StudyTopic).filter(StudyTopic.id == topic_id, StudyTopic.user_id == current_user.id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Study topic not found")

    was_completed = topic.is_completed
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(topic, k, v)

    if payload.is_completed is True and not was_completed:
        now = datetime.now(timezone.utc)
        topic.status = "completed"
        topic.completed_at = now
        topic.revision_count += 1
        # Spaced revision intervals: +1d, +3d, +7d, +14d
        days_gap = [1, 3, 7, 14][min(3, topic.revision_count - 1)]
        topic.next_revision_date = (now.date() + timedelta(days=days_gap)).strftime("%Y-%m-%d")

        plan = db.query(StudyPlan).filter(StudyPlan.id == topic.study_plan_id).first()
        subj = db.query(StudySubject).filter(StudySubject.id == topic.subject_id).first()
        today_str = now.strftime("%Y-%m-%d")
        if plan:
            if plan.last_studied_date != today_str:
                plan.streak_days += 1
                plan.last_studied_date = today_str

        db.add(
            WorkHistory(
                user_id=current_user.id,
                study_topic_id=topic.id,
                task_name=topic.title,
                description=f"Chapter: {topic.chapter}",
                category_name="Study",
                actual_completion_date=now,
                completion_time=now,
                time_spent_minutes=topic.actual_minutes or topic.estimated_minutes,
                notes=topic.notes,
                related_study_topic=f"{subj.name if subj else 'Study'} > {topic.chapter}",
                completion_status="completed",
                achievement_details=f"Completed study topic ({topic.topic_type}): {topic.title}",
            )
        )
    elif payload.is_completed is False and was_completed:
        topic.status = "pending"
        topic.completed_at = None

    db.commit()
    db.refresh(topic)
    return topic


@router.get("/plans/{plan_id}/export/pdf")
def download_study_plan_pdf(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")
    topics = (
        db.query(StudyTopic)
        .filter(StudyTopic.study_plan_id == plan.id)
        .order_by(StudyTopic.week_number.asc(), StudyTopic.day_number.asc(), StudyTopic.position.asc())
        .all()
    )
    pdf_bytes = export_study_plan_pdf(plan, topics)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{plan.title[:40]}.pdf"'},
    )


@router.get("/plans/{plan_id}/export/ics")
def download_study_plan_ics(
    plan_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")
    topics = db.query(StudyTopic).filter(StudyTopic.study_plan_id == plan.id).order_by(StudyTopic.position.asc()).all()
    ics_text = export_study_plan_ics(plan, topics)
    return Response(
        content=ics_text,
        media_type="text/calendar",
        headers={"Content-Disposition": f'attachment; filename="{plan.title[:40]}.ics"'},
    )


@router.delete("/plans/{plan_id}")
def delete_study_plan(
    plan_id: str,
    delete_history: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.api.v1.recycle_bin import _soft_delete_one

    name = _soft_delete_one(
        db, current_user.id, "study_plan", plan_id, datetime.now(timezone.utc), delete_history=delete_history
    )
    if name is None:
        raise HTTPException(status_code=404, detail="Study plan not found")
    db.commit()
    return {"message": f"Study plan '{name}' moved to Recycle Bin.", "id": plan_id}


@router.delete("/subjects/{subject_id}")
def delete_study_subject(
    subject_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.api.v1.recycle_bin import _soft_delete_one

    name = _soft_delete_one(db, current_user.id, "study_subject", subject_id, datetime.now(timezone.utc))
    if name is None:
        raise HTTPException(status_code=404, detail="Study subject not found")
    db.commit()
    return {"message": f"Subject '{name}' moved to Recycle Bin.", "id": subject_id}


@router.delete("/topics/{topic_id}")
def delete_study_topic(
    topic_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.api.v1.recycle_bin import _soft_delete_one

    name = _soft_delete_one(db, current_user.id, "study_topic", topic_id, datetime.now(timezone.utc))
    if name is None:
        raise HTTPException(status_code=404, detail="Study topic not found")
    db.commit()
    return {"message": f"Topic '{name}' moved to Recycle Bin.", "id": topic_id}
