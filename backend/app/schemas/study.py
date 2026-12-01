"""Pydantic schemas for Study Planner and AI Study Breakdown Engine."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class StudyPlanCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=250)
    description: str = ""
    raw_content: str = Field(..., min_length=1)
    source_type: str = "text"
    source_filename: Optional[str] = None
    start_date: str  # YYYY-MM-DD
    target_completion_date: Optional[str] = None
    available_hours_per_day: float = Field(default=3.0, ge=0.5, le=18.0)
    study_days: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    preferred_study_times: List[str] = Field(default_factory=lambda: ["08:00", "16:00"])
    break_duration_minutes: int = Field(default=10, ge=0, le=120)
    weekly_revision_days: List[int] = Field(default_factory=lambda: [6])
    exam_dates: List[Dict[str, str]] = Field(default_factory=list)
    priority_subjects: List[str] = Field(default_factory=list)
    daily_task_limit: int = Field(default=5, ge=1, le=30)


class StudyPlanReschedule(BaseModel):
    start_date: Optional[str] = None
    target_completion_date: Optional[str] = None
    available_hours_per_day: Optional[float] = Field(default=None, ge=0.5, le=18.0)
    study_days: Optional[List[int]] = None
    preferred_study_times: Optional[List[str]] = None
    break_duration_minutes: Optional[int] = None
    weekly_revision_days: Optional[List[int]] = None
    exam_dates: Optional[List[Dict[str, str]]] = None
    priority_subjects: Optional[List[str]] = None
    daily_task_limit: Optional[int] = Field(default=None, ge=1, le=30)
    preserve_completed: bool = True


class StudyTopicUpdate(BaseModel):
    chapter: Optional[str] = None
    title: Optional[str] = None
    subtopics: Optional[List[str]] = None
    dependencies: Optional[List[str]] = None
    topic_type: Optional[str] = None
    difficulty: Optional[str] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=600)
    actual_minutes: Optional[int] = Field(default=None, ge=0, le=2000)
    scheduled_date: Optional[str] = None
    scheduled_start_time: Optional[str] = None
    week_number: Optional[int] = None
    day_number: Optional[int] = None
    status: Optional[str] = None
    is_completed: Optional[bool] = None
    notes: Optional[str] = None


class StudyTopicOut(BaseModel):
    id: str
    study_plan_id: str
    subject_id: str
    chapter: str
    title: str
    subtopics: List[str]
    dependencies: List[str]
    topic_type: str
    difficulty: str
    estimated_minutes: int
    actual_minutes: int
    scheduled_date: Optional[str]
    scheduled_start_time: Optional[str]
    week_number: int
    day_number: int
    status: str
    is_completed: bool
    completed_at: Optional[datetime]
    next_revision_date: Optional[str]
    revision_count: int
    notes: str
    position: int

    model_config = {"from_attributes": True}


class StudySubjectOut(BaseModel):
    id: str
    name: str
    color: str
    priority: str
    position: int
    topics: List[StudyTopicOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class StudyPlanOut(BaseModel):
    id: str
    title: str
    description: str
    source_type: str
    source_filename: Optional[str]
    raw_content: str
    line_count: int
    start_date: str
    target_completion_date: Optional[str]
    available_hours_per_day: float
    study_days: List[int]
    preferred_study_times: List[str]
    break_duration_minutes: int
    weekly_revision_days: List[int]
    exam_dates: List[Dict[str, Any]]
    priority_subjects: List[str]
    daily_task_limit: int
    processing_status: str
    processing_progress: int
    total_chunks: int
    processed_chunks: int
    processing_error: Optional[str]
    streak_days: int
    last_studied_date: Optional[str]
    created_at: datetime
    subjects: List[StudySubjectOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}
