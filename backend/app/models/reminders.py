"""Smart reminder engine, recurring schedule occurrences, and notification delivery logs."""

from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class Reminder(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "reminders"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    task_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    study_topic_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("study_topics.id", ondelete="SET NULL"), nullable=True
    )
    habit_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("habits.id", ondelete="SET NULL"), nullable=True
    )
    note_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("notes.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reminder_date: Mapped[str] = mapped_column(String(16), nullable=False, index=True)  # YYYY-MM-DD
    exact_time: Mapped[str] = mapped_column(String(10), nullable=False)  # HH:MM
    start_time: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # HH:MM
    end_time: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # HH:MM
    # Repeat interval types: none | minutes | hours | daily | weekly | monthly | weekdays | custom
    repeat_interval_type: Mapped[str] = mapped_column(String(24), default="none", nullable=False)
    repeat_interval_value: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    repeat_frequency_limit: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    repeat_weekdays: Mapped[list] = mapped_column(JSON, default=list, nullable=False)  # [0..6] Mon..Sun
    custom_cron: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    notification_sound: Mapped[str] = mapped_column(String(64), default="chime", nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    notification_type: Mapped[str] = mapped_column(String(32), default="push_and_inapp", nullable=False)
    snooze_duration_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    auto_repeat: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    next_trigger_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_triggered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    snoozed_until: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    trigger_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class ReminderSchedule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Materialized upcoming/fired occurrence slots with idempotency key to prevent duplicates."""

    __tablename__ = "reminder_schedules"
    __table_args__ = (UniqueConstraint("reminder_id", "idempotency_key", name="uq_reminder_occurrence"),)

    reminder_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("reminders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    # Status: pending | sent | snoozed | completed | cancelled | skipped_quiet_hours
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False, index=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fired_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class NotificationLog(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "notification_logs"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reminder_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("reminders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    task_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    # Channel: in_app | web_push | fcm | local_android | morning_briefing | evening_review
    channel: Mapped[str] = mapped_column(String(32), default="in_app", nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    body: Mapped[str] = mapped_column(Text, default="", nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # Status: delivered | failed | queued | read | acted | acknowledged | dismissed | snoozed
    status: Mapped[str] = mapped_column(String(24), default="delivered", nullable=False, index=True)
    action_taken: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    dedup_key: Mapped[Optional[str]] = mapped_column(String(160), nullable=True, index=True)
    dismissed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
