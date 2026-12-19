"""User, UserSettings, and PushSubscription ORM models."""

from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import TimestampMixin, UUIDPrimaryKeyMixin


class User(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    username: Mapped[str] = mapped_column(String(100), nullable=False)
    full_name: Mapped[str] = mapped_column(String(150), default="", nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    avatar_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    settings: Mapped["UserSettings"] = relationship(
        "UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserSettings(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False, index=True
    )
    morning_briefing_time: Mapped[str] = mapped_column(String(10), default="06:00", nullable=False)
    morning_notification_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    morning_first_reminder_time: Mapped[str] = mapped_column(String(10), default="06:00", nullable=False)
    morning_repeat_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    morning_repeat_interval_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    morning_max_attempts: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    morning_end_time: Mapped[str] = mapped_column(String(10), default="08:00", nullable=False)
    morning_stop_on_ack: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    morning_acknowledged_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    morning_opened_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    evening_review_time: Mapped[str] = mapped_column(String(10), default="21:00", nullable=False)
    evening_notification_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evening_repeat_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evening_repeat_interval_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    evening_max_attempts: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    evening_end_time: Mapped[str] = mapped_column(String(10), default="23:00", nullable=False)
    evening_stop_on_complete: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    intention_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    intention_time: Mapped[str] = mapped_column(String(10), default="06:15", nullable=False)
    intention_repeat_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    intention_repeat_interval_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)
    intention_max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    intention_end_time: Mapped[str] = mapped_column(String(10), default="08:30", nullable=False)
    intention_answered_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    default_reminder_interval_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    working_hours_start: Mapped[str] = mapped_column(String(10), default="09:00", nullable=False)
    working_hours_end: Mapped[str] = mapped_column(String(10), default="18:00", nullable=False)
    study_hours_start: Mapped[str] = mapped_column(String(10), default="07:00", nullable=False)
    study_hours_end: Mapped[str] = mapped_column(String(10), default="22:00", nullable=False)
    quiet_hours_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quiet_hours_start: Mapped[str] = mapped_column(String(10), default="23:00", nullable=False)
    quiet_hours_end: Mapped[str] = mapped_column(String(10), default="05:30", nullable=False)
    notification_sound: Mapped[str] = mapped_column(String(64), default="chime", nullable=False)
    notifications_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_snooze_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    notification_dismissed_retention_days: Mapped[int] = mapped_column(Integer, default=7, nullable=False)
    notification_read_retention_days: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    notification_auto_cleanup_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    theme: Mapped[str] = mapped_column(String(32), default="dark", nullable=False)
    accent_color: Mapped[str] = mapped_column(String(32), default="indigo", nullable=False)
    language: Mapped[str] = mapped_column(String(16), default="en", nullable=False)
    high_energy_period: Mapped[str] = mapped_column(String(32), default="morning", nullable=False)
    daily_motivation_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_personalization_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_require_confirmation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    ai_provider: Mapped[str] = mapped_column(String(32), default="local_heuristic", nullable=False)
    ai_model: Mapped[str] = mapped_column(String(64), default="gpt-4o-mini", nullable=False)
    # Never expose stored server API keys back to frontend in plaintext.
    ai_custom_base_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    user: Mapped["User"] = relationship("User", back_populates="settings")


class PushSubscription(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Stores Web Push VAPID subscriptions and Capacitor FCM device tokens per user."""

    __tablename__ = "push_subscriptions"
    __table_args__ = (UniqueConstraint("user_id", "endpoint", name="uq_push_user_endpoint"),)

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    platform: Mapped[str] = mapped_column(String(24), default="web", nullable=False)  # web | android_fcm | desktop
    endpoint: Mapped[str] = mapped_column(Text, nullable=False)
    p256dh: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    auth_key: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    fcm_token: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    device_label: Mapped[str] = mapped_column(String(120), default="Browser", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
