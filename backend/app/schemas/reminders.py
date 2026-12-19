"""Pydantic schemas for Smart Reminders and Notification Logs."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class ReminderCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=250)
    description: str = ""
    task_id: Optional[str] = None
    study_topic_id: Optional[str] = None
    habit_id: Optional[str] = None
    reminder_date: str  # YYYY-MM-DD
    exact_time: str  # HH:MM
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    repeat_interval_type: str = "none"
    # none | minutes | hours | daily | weekly | monthly | weekdays | custom
    repeat_interval_value: int = Field(default=0, ge=0, le=10080)
    repeat_frequency_limit: Optional[int] = Field(default=None, ge=1, le=500)
    repeat_weekdays: List[int] = Field(default_factory=list)
    custom_cron: Optional[str] = None
    notification_sound: str = "chime"
    priority: str = "medium"
    notification_type: str = "push_and_inapp"
    snooze_duration_minutes: int = Field(default=10, ge=1, le=240)
    auto_repeat: bool = True
    is_active: bool = True
    timezone: Optional[str] = None


class ReminderUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    reminder_date: Optional[str] = None
    exact_time: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    repeat_interval_type: Optional[str] = None
    repeat_interval_value: Optional[int] = Field(default=None, ge=0, le=10080)
    repeat_frequency_limit: Optional[int] = None
    repeat_weekdays: Optional[List[int]] = None
    notification_sound: Optional[str] = None
    priority: Optional[str] = None
    notification_type: Optional[str] = None
    snooze_duration_minutes: Optional[int] = None
    auto_repeat: Optional[bool] = None
    is_active: Optional[bool] = None
    timezone: Optional[str] = None


class ReminderOut(BaseModel):
    id: str
    task_id: Optional[str]
    study_topic_id: Optional[str]
    habit_id: Optional[str]
    title: str
    description: str
    reminder_date: str
    exact_time: str
    start_time: Optional[str]
    end_time: Optional[str]
    repeat_interval_type: str
    repeat_interval_value: int
    repeat_frequency_limit: Optional[int]
    repeat_weekdays: List[int]
    notification_sound: str
    priority: str
    notification_type: str
    snooze_duration_minutes: int
    auto_repeat: bool
    is_active: bool
    is_completed: bool
    timezone: str
    next_trigger_at: Optional[datetime]
    last_triggered_at: Optional[datetime]
    snoozed_until: Optional[datetime]
    trigger_count: int
    created_at: datetime

    model_config = {"from_attributes": True}


class ReminderActionRequest(BaseModel):
    action: str  # complete | snooze | remind_again | dismiss
    snooze_minutes: Optional[int] = Field(default=None, ge=1, le=240)


class NotificationLogActionRequest(BaseModel):
    action: str  # open | dismiss | acknowledge | done | complete | snooze
    snooze_minutes: Optional[int] = Field(default=None, ge=1, le=1440)


class NotificationLogOut(BaseModel):
    id: str
    reminder_id: Optional[str]
    task_id: Optional[str]
    channel: str
    title: str
    body: str
    payload: dict
    status: str
    action_taken: Optional[str]
    is_read: bool
    dismissed_at: Optional[datetime] = None
    acknowledged_at: Optional[datetime] = None
    error_message: Optional[str]
    delivered_at: Optional[datetime]
    created_at: datetime

    model_config = {"from_attributes": True}
