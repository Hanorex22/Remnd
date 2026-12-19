"""Study Resource Recommendations API: topic resources, daily cards, save to notes, and task approval."""

from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.study import StudyPlan, StudyResource, StudySubject, StudyTopic
from app.models.tasks import Note, Task
from app.models.user import User
from app.services.resource_engine import (
    generate_resources_for_study_plan,
    recommend_resources_for_topic,
    verify_url_accessible,
)

router = APIRouter(prefix="/study", tags=["Study Resources"])


class ResourceUpdateRequest(BaseModel):
    is_completed: Optional[bool] = None
    is_saved: Optional[bool] = None
    user_feedback: Optional[str] = None
    title: Optional[str] = None
    url: Optional[str] = None
    platform_name: Optional[str] = None
    pricing_tier: Optional[str] = None


class ApproveResourceTaskItem(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    priority: str = "medium"
    estimated_minutes: int = Field(default=30, ge=5, le=480)
    due_date: Optional[str] = None


class ApproveResourceTasksRequest(BaseModel):
    tasks: List[ApproveResourceTaskItem] = Field(default_factory=list)


@router.post("/plans/{plan_id}/research-resources")
def research_plan_resources(
    plan_id: str,
    verify_live: bool = False,
    skill_level: Optional[str] = None,
    free_only: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plan = db.query(StudyPlan).filter(StudyPlan.id == plan_id, StudyPlan.user_id == current_user.id, StudyPlan.deleted_at.is_(None)).first()
    if not plan:
        raise HTTPException(status_code=404, detail="Study plan not found")
    count = generate_resources_for_study_plan(
        db, plan, verify_live=verify_live, skill_level=skill_level, free_only=free_only
    )
    return {"plan_id": plan.id, "resources_created": count}


@router.get("/plans/{plan_id}/resources")
def list_plan_resources(
    plan_id: str,
    scheduled_date: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(StudyResource).filter(StudyResource.study_plan_id == plan_id, StudyResource.user_id == current_user.id)
    if scheduled_date:
        q = q.filter(StudyResource.scheduled_date == scheduled_date)
    return q.order_by(StudyResource.scheduled_date.asc(), StudyResource.created_at.asc()).all()


@router.get("/resources/today")
def get_todays_learning_resources(
    date: Optional[str] = None,
    plan_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    target_date = date or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    q = db.query(StudyTopic).filter(
        StudyTopic.user_id == current_user.id,
        StudyTopic.deleted_at.is_(None),
        StudyTopic.scheduled_date == target_date,
    )
    if plan_id:
        q = q.filter(StudyTopic.study_plan_id == plan_id)
    topics = q.order_by(StudyTopic.scheduled_start_time.asc()).all()

    # Fallback: if no topics on exact date, show next upcoming scheduled topics for the active plan
    if not topics and plan_id:
        topics = (
            db.query(StudyTopic)
            .filter(StudyTopic.user_id == current_user.id, StudyTopic.study_plan_id == plan_id, StudyTopic.deleted_at.is_(None))
            .order_by(StudyTopic.scheduled_date.asc(), StudyTopic.position.asc())
            .limit(3)
            .all()
        )

    out = []
    for t in topics:
        resources = (
            db.query(StudyResource)
            .filter(StudyResource.study_topic_id == t.id, StudyResource.user_id == current_user.id)
            .all()
        )
        out.append(
            {
                "topic_id": t.id,
                "topic_title": t.title,
                "scheduled_date": t.scheduled_date,
                "scheduled_start_time": t.scheduled_start_time,
                "resources": resources,
            }
        )
    return {"date": target_date, "topics": out}


@router.patch("/resources/{resource_id}")
def update_study_resource(
    resource_id: str,
    payload: ResourceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = db.query(StudyResource).filter(StudyResource.id == resource_id, StudyResource.user_id == current_user.id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Study resource not found")
    updates = payload.model_dump(exclude_unset=True)
    if "url" in updates and updates["url"]:
        ok, note = verify_url_accessible(updates["url"])
        res.is_verified = ok
        res.verification_note = note
    for k, v in updates.items():
        setattr(res, k, v)
    db.commit()
    db.refresh(res)
    return res


@router.post("/resources/{resource_id}/save-to-notes", status_code=201)
def save_resource_to_notepad(
    resource_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    res = db.query(StudyResource).filter(StudyResource.id == resource_id, StudyResource.user_id == current_user.id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Study resource not found")
    body = (
        f"Platform: {res.platform_name} ({res.pricing_tier})\n"
        f"Link: {res.url}\n"
        f"Objective: {res.learning_objective}\n"
        f"Practice: {res.recommended_practice}\n"
        f"Assignment: {res.suggested_assignment}\n"
    )
    note = Note(
        user_id=current_user.id,
        study_topic_id=res.study_topic_id,
        title=f"Study Resource: {res.title}",
        content=body,
        tags=["study-resource", res.resource_type],
        word_count=len(body.split()),
        char_count=len(body),
    )
    res.is_saved = True
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"note_id": note.id, "title": note.title}


@router.post("/resources/{resource_id}/approve-tasks")
def approve_resource_tasks(
    resource_id: str,
    payload: ApproveResourceTasksRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create ONLY user-approved suggested tasks while preventing duplicates."""
    res = db.query(StudyResource).filter(StudyResource.id == resource_id, StudyResource.user_id == current_user.id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Study resource not found")

    existing_titles = {
        t.title.strip().lower()
        for t in db.query(Task).filter(Task.user_id == current_user.id, Task.deleted_at.is_(None)).all()
    }
    created_ids = []
    skipped_duplicates = []
    for item in payload.tasks:
        norm = item.title.strip().lower()
        if norm in existing_titles:
            skipped_duplicates.append(item.title)
            continue
        due_dt = (
            datetime.strptime(item.due_date, "%Y-%m-%d").replace(hour=17, tzinfo=timezone.utc)
            if item.due_date
            else None
        )
        t = Task(
            user_id=current_user.id,
            study_topic_id=res.study_topic_id,
            title=item.title.strip(),
            description=f"From study resource: {res.title} ({res.url})",
            priority=item.priority,
            estimated_minutes=item.estimated_minutes,
            due_date=due_dt,
        )
        db.add(t)
        db.flush()
        created_ids.append(t.id)
        existing_titles.add(norm)
    db.commit()
    return {"created_count": len(created_ids), "skipped_duplicates": skipped_duplicates, "task_ids": created_ids}


@router.post("/resources/{resource_id}/replace")
def replace_study_resource(
    resource_id: str,
    verify_live: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Replace a resource with an alternative verified recommendation for the same topic."""
    res = db.query(StudyResource).filter(StudyResource.id == resource_id, StudyResource.user_id == current_user.id).first()
    if not res:
        raise HTTPException(status_code=404, detail="Study resource not found")
    topic = db.query(StudyTopic).filter(StudyTopic.id == res.study_topic_id).first()
    if not topic:
        raise HTTPException(status_code=404, detail="Study topic not found")
    subj = db.query(StudySubject).filter(StudySubject.id == topic.subject_id).first()
    existing_urls = {
        r.url
        for r in db.query(StudyResource)
        .filter(StudyResource.study_topic_id == topic.id, StudyResource.user_id == current_user.id)
        .all()
    }
    alts = recommend_resources_for_topic(
        topic,
        subj.name if subj else "Study",
        verify_live=verify_live,
        limit=1,
        exclude_urls=existing_urls,
    )
    if not alts:
        raise HTTPException(status_code=404, detail="No alternative resource available")
    alt = alts[0]
    res.title = alt["title"]
    res.url = alt["url"]
    res.platform_name = alt["platform_name"]
    res.resource_type = alt["resource_type"]
    res.pricing_tier = alt["pricing_tier"]
    res.is_verified = alt["is_verified"]
    res.verification_note = alt["verification_note"]
    db.commit()
    db.refresh(res)
    return res
