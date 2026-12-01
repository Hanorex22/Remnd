"""Pydantic schemas for Habits, Goals, Focus Sessions, Daily Reviews, Calendar, and AI Chat."""

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class HabitCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=200)
    description: str = ""
    frequency: str = "daily"
    schedule_days: List[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4, 5, 6])
    target_per_period: int = Field(default=1, ge=1, le=50)
    reminder_time: Optional[str] = None
    color: str = "#10b981"


class HabitUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    frequency: Optional[str] = None
    schedule_days: Optional[List[int]] = None
    target_per_period: Optional[int] = None
    reminder_time: Optional[str] = None
    color: Optional[str] = None
    is_active: Optional[bool] = None


class HabitLogCreate(BaseModel):
    log_date: str  # YYYY-MM-DD
    completed: bool = True
    count: int = 1
    notes: str = ""


class HabitOut(BaseModel):
    id: str
    title: str
    description: str
    frequency: str
    schedule_days: List[int]
    target_per_period: int
    reminder_time: Optional[str]
    color: str
    current_streak: int
    best_streak: int
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class GoalCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=250)
    description: str = ""
    category: str = "Personal"
    target_date: Optional[str] = None
    target_value: int = Field(default=100, ge=1)
    current_value: int = Field(default=0, ge=0)
    unit: str = "%"


class GoalUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    target_date: Optional[str] = None
    target_value: Optional[int] = None
    current_value: Optional[int] = None
    unit: Optional[str] = None
    status: Optional[str] = None


class GoalOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    target_date: Optional[str]
    target_value: int
    current_value: int
    unit: str
    status: str
    created_at: datetime

    model_config = {"from_attributes": True}


class FocusSessionStart(BaseModel):
    task_id: Optional[str] = None
    study_topic_id: Optional[str] = None
    session_type: str = "focus"  # focus | short_break | long_break | custom
    planned_minutes: int = Field(default=25, ge=1, le=240)
    notes: str = ""


class FocusSessionFinish(BaseModel):
    actual_minutes: Optional[int] = Field(default=None, ge=0, le=600)
    status: str = "completed"  # completed | aborted
    notes: Optional[str] = None


class FocusSessionOut(BaseModel):
    id: str
    task_id: Optional[str]
    study_topic_id: Optional[str]
    session_type: str
    planned_minutes: int
    actual_minutes: int
    started_at: datetime
    ended_at: Optional[datetime]
    status: str
    notes: str

    model_config = {"from_attributes": True}


class CalendarEventCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=250)
    description: str = ""
    category: str = "personal"
    color: str = "#6366f1"
    start_at: datetime
    end_at: datetime
    all_day: bool = False
    location: str = ""
    task_id: Optional[str] = None
    study_topic_id: Optional[str] = None


class CalendarEventUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    color: Optional[str] = None
    start_at: Optional[datetime] = None
    end_at: Optional[datetime] = None
    all_day: Optional[bool] = None
    location: Optional[str] = None


class CalendarEventOut(BaseModel):
    id: str
    task_id: Optional[str]
    study_topic_id: Optional[str]
    title: str
    description: str
    category: str
    color: str
    start_at: datetime
    end_at: datetime
    all_day: bool
    location: str

    model_config = {"from_attributes": True}


class DailyReviewSubmit(BaseModel):
    review_date: str  # YYYY-MM-DD
    accomplishments: str = ""
    difficulties: str = ""
    improvements: str = ""
    carry_forward_notes: str = ""
    activity_statuses: List[Dict[str, Any]] = Field(default_factory=list)
    checkpoint_answers: Dict[str, str] = Field(default_factory=dict)
    carry_forward_selections: List[Dict[str, Any]] = Field(default_factory=list)


class CarryForwardItemInput(BaseModel):
    id: str
    item_type: str = "task"
    title: str
    duration_minutes: int = Field(default=45, ge=5, le=480)
    priority: str = "medium"
    remaining_work: str = ""


class ProposeNextDayScheduleRequest(BaseModel):
    target_date: Optional[str] = None
    items: List[CarryForwardItemInput] = Field(default_factory=list)


class ApprovedScheduleSlot(BaseModel):
    id: str
    item_type: str = "task"
    title: str
    start_time: str  # HH:MM
    duration_minutes: int = Field(default=45, ge=5, le=480)
    remaining_work: str = ""


class ApproveNextDayScheduleRequest(BaseModel):
    target_date: str  # YYYY-MM-DD
    review_date: Optional[str] = None
    slots: List[ApprovedScheduleSlot] = Field(default_factory=list)


class NextDayActionRequest(BaseModel):
    item_id: str
    item_type: str = "task"  # task | study_topic
    action: str  # carry_forward | reschedule | skip | delete | break_down
    target_date: Optional[str] = None
    subtask_titles: Optional[List[str]] = None


class AIChatRequest(BaseModel):
    session_id: str = "default"
    message: str = Field(..., min_length=1, max_length=4000)
    confirm_action_id: Optional[str] = None
