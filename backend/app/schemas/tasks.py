"""Pydantic schemas for categories, lists, tasks, subtasks, notes, and work history."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class CategoryCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    color: str = "#6366f1"
    icon: str = "folder"


class CategoryOut(BaseModel):
    id: str
    name: str
    color: str
    icon: str
    is_default: bool

    model_config = {"from_attributes": True}


class TaskListCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=150)
    description: str = ""
    color: str = "#6366f1"
    category_id: Optional[str] = None
    is_repeating_checklist: bool = False
    repeat_pattern: Optional[str] = None


class TaskListUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=150)
    description: Optional[str] = None
    color: Optional[str] = None
    category_id: Optional[str] = None
    is_archived: Optional[bool] = None
    is_repeating_checklist: Optional[bool] = None
    repeat_pattern: Optional[str] = None


class TaskListOut(BaseModel):
    id: str
    category_id: Optional[str]
    name: str
    description: str
    color: str
    is_archived: bool
    is_repeating_checklist: bool
    repeat_pattern: Optional[str]
    sort_order: int
    created_at: datetime

    model_config = {"from_attributes": True}


class SubtaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)


class SubtaskUpdate(BaseModel):
    title: Optional[str] = None
    is_completed: Optional[bool] = None


class SubtaskOut(BaseModel):
    id: str
    task_id: str
    title: str
    is_completed: bool
    completed_at: Optional[datetime]
    position: int

    model_config = {"from_attributes": True}


class TaskCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    description: str = ""
    notes: str = ""
    list_id: Optional[str] = None
    category_id: Optional[str] = None
    study_topic_id: Optional[str] = None
    status: str = "not_started"
    priority: str = "medium"
    is_urgent: bool = False
    is_important: bool = False
    energy_level: str = "medium"
    tags: List[str] = Field(default_factory=list)
    start_date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    reminder_time: Optional[datetime] = None
    estimated_minutes: int = Field(default=30, ge=1, le=1440)
    is_template: bool = False
    subtasks: List[str] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    description: Optional[str] = None
    notes: Optional[str] = None
    list_id: Optional[str] = None
    category_id: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    is_urgent: Optional[bool] = None
    is_important: Optional[bool] = None
    energy_level: Optional[str] = None
    tags: Optional[List[str]] = None
    start_date: Optional[datetime] = None
    due_date: Optional[datetime] = None
    reminder_time: Optional[datetime] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    actual_minutes: Optional[int] = Field(default=None, ge=0, le=10000)
    achievement_details: Optional[str] = None


class TaskOut(BaseModel):
    id: str
    list_id: Optional[str]
    category_id: Optional[str]
    study_topic_id: Optional[str]
    title: str
    description: str
    notes: str
    status: str
    priority: str
    is_urgent: bool
    is_important: bool
    energy_level: str
    tags: List[str]
    start_date: Optional[datetime]
    due_date: Optional[datetime]
    reminder_time: Optional[datetime]
    estimated_minutes: int
    actual_minutes: int
    completed_at: Optional[datetime]
    is_template: bool
    position: int
    deleted_at: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    subtasks: List[SubtaskOut] = Field(default_factory=list)

    model_config = {"from_attributes": True}


class WorkHistoryOut(BaseModel):
    id: str
    task_id: Optional[str]
    study_topic_id: Optional[str]
    focus_session_id: Optional[str]
    task_name: str
    description: str
    category_name: str
    original_scheduled_date: Optional[datetime]
    actual_completion_date: datetime
    start_time: Optional[datetime]
    completion_time: datetime
    time_spent_minutes: int
    notes: str
    attachments_meta: list
    related_study_topic: Optional[str]
    completion_status: str
    achievement_details: str
    created_at: datetime

    model_config = {"from_attributes": True}


class NoteCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=250)
    content: str = ""
    category_id: Optional[str] = None
    study_topic_id: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    is_pinned: bool = False


class NoteUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    category_id: Optional[str] = None
    tags: Optional[List[str]] = None
    is_pinned: Optional[bool] = None


class NoteOut(BaseModel):
    id: str
    category_id: Optional[str]
    study_topic_id: Optional[str]
    title: str
    content: str
    tags: List[str]
    is_pinned: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
