"""Pydantic schemas for authentication, user profile, settings, and push subscriptions."""

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class UserRegister(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    username: str = Field(..., min_length=2, max_length=100)
    full_name: str = Field(default="", max_length=150)
    password: str = Field(..., min_length=6, max_length=128)


class UserLogin(BaseModel):
    email: str
    password: str


class RefreshTokenRequest(BaseModel):
    refresh_token: str


class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(..., min_length=6, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    username: str
    full_name: str
    avatar_url: Optional[str] = None
    sync_version: int
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class UserProfileUpdate(BaseModel):
    username: Optional[str] = Field(default=None, min_length=2, max_length=100)
    full_name: Optional[str] = Field(default=None, max_length=150)
    avatar_url: Optional[str] = None


class UserSettingsOut(BaseModel):
    id: str
    user_id: str
    morning_briefing_time: str
    morning_notification_enabled: bool
    morning_first_reminder_time: str
    morning_repeat_enabled: bool
    morning_repeat_interval_minutes: int
    morning_max_attempts: int
    morning_end_time: str
    morning_stop_on_ack: bool
    morning_acknowledged_date: Optional[str] = None
    morning_opened_date: Optional[str] = None
    evening_review_time: str
    evening_notification_enabled: bool
    evening_repeat_enabled: bool
    evening_repeat_interval_minutes: int
    evening_max_attempts: int
    evening_end_time: str
    evening_stop_on_complete: bool
    intention_enabled: bool
    intention_time: str
    intention_repeat_enabled: bool
    intention_repeat_interval_minutes: int
    intention_max_attempts: int
    intention_end_time: str
    intention_answered_date: Optional[str] = None
    default_reminder_interval_minutes: int
    timezone: str
    working_hours_start: str
    working_hours_end: str
    study_hours_start: str
    study_hours_end: str
    quiet_hours_enabled: bool
    quiet_hours_start: str
    quiet_hours_end: str
    notification_sound: str
    notifications_enabled: bool
    default_snooze_minutes: int
    notification_dismissed_retention_days: int
    notification_read_retention_days: int
    notification_auto_cleanup_enabled: bool
    theme: str
    accent_color: str
    language: str
    high_energy_period: str
    daily_motivation_enabled: bool
    ai_enabled: bool
    ai_personalization_enabled: bool
    ai_require_confirmation: bool
    ai_provider: str
    ai_model: str
    ai_custom_base_url: Optional[str] = None

    model_config = {"from_attributes": True}


class UserSettingsUpdate(BaseModel):
    morning_briefing_time: Optional[str] = None
    morning_notification_enabled: Optional[bool] = None
    morning_first_reminder_time: Optional[str] = None
    morning_repeat_enabled: Optional[bool] = None
    morning_repeat_interval_minutes: Optional[int] = Field(default=None, ge=1, le=720)
    morning_max_attempts: Optional[int] = Field(default=None, ge=1, le=50)
    morning_end_time: Optional[str] = None
    morning_stop_on_ack: Optional[bool] = None
    evening_review_time: Optional[str] = None
    evening_notification_enabled: Optional[bool] = None
    evening_repeat_enabled: Optional[bool] = None
    evening_repeat_interval_minutes: Optional[int] = Field(default=None, ge=1, le=720)
    evening_max_attempts: Optional[int] = Field(default=None, ge=1, le=50)
    evening_end_time: Optional[str] = None
    evening_stop_on_complete: Optional[bool] = None
    intention_enabled: Optional[bool] = None
    intention_time: Optional[str] = None
    intention_repeat_enabled: Optional[bool] = None
    intention_repeat_interval_minutes: Optional[int] = Field(default=None, ge=1, le=720)
    intention_max_attempts: Optional[int] = Field(default=None, ge=1, le=50)
    intention_end_time: Optional[str] = None
    default_reminder_interval_minutes: Optional[int] = Field(default=None, ge=1, le=1440)
    timezone: Optional[str] = None
    working_hours_start: Optional[str] = None
    working_hours_end: Optional[str] = None
    study_hours_start: Optional[str] = None
    study_hours_end: Optional[str] = None
    quiet_hours_enabled: Optional[bool] = None
    quiet_hours_start: Optional[str] = None
    quiet_hours_end: Optional[str] = None
    notification_sound: Optional[str] = None
    notifications_enabled: Optional[bool] = None
    default_snooze_minutes: Optional[int] = Field(default=None, ge=1, le=240)
    notification_dismissed_retention_days: Optional[int] = Field(default=None, ge=1, le=365)
    notification_read_retention_days: Optional[int] = Field(default=None, ge=1, le=365)
    notification_auto_cleanup_enabled: Optional[bool] = None
    theme: Optional[str] = None
    accent_color: Optional[str] = None
    language: Optional[str] = None
    high_energy_period: Optional[str] = None
    daily_motivation_enabled: Optional[bool] = None
    ai_enabled: Optional[bool] = None
    ai_personalization_enabled: Optional[bool] = None
    ai_require_confirmation: Optional[bool] = None
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None
    ai_custom_base_url: Optional[str] = None


class PushSubscriptionCreate(BaseModel):
    platform: str = "web"  # web | android_fcm | desktop
    endpoint: str
    p256dh: Optional[str] = None
    auth_key: Optional[str] = None
    fcm_token: Optional[str] = None
    device_label: str = "Browser"
