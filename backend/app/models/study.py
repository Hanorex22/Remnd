"""Study Planner, AI Study Breakdown, subjects, topics, and study sessions models."""

from datetime import datetime
from typing import List, Optional

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class StudyPlan(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "study_plans"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), default="text", nullable=False)  # text|pdf|docx|txt|csv|md
    source_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    # Original study document is preserved untouched even when regenerating schedules.
    raw_content: Mapped[str] = mapped_column(Text, nullable=False)
    line_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Schedule configuration
    start_date: Mapped[str] = mapped_column(String(16), nullable=False)  # YYYY-MM-DD
    target_completion_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    available_hours_per_day: Mapped[float] = mapped_column(Float, default=3.0, nullable=False)
    study_days: Mapped[list] = mapped_column(JSON, default=lambda: [0, 1, 2, 3, 4, 5, 6], nullable=False)
    preferred_study_times: Mapped[list] = mapped_column(JSON, default=lambda: ["08:00", "16:00"], nullable=False)
    break_duration_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    weekly_revision_days: Mapped[list] = mapped_column(JSON, default=lambda: [6], nullable=False)
    exam_dates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    priority_subjects: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    daily_task_limit: Mapped[int] = mapped_column(Integer, default=5, nullable=False)
    # Processing status: pending | processing | completed | failed
    processing_status: Mapped[str] = mapped_column(String(24), default="completed", nullable=False)
    processing_progress: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    total_chunks: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    processed_chunks: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    processing_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    streak_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_studied_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)

    subjects: Mapped[List["StudySubject"]] = relationship(
        "StudySubject", back_populates="plan", cascade="all, delete-orphan", order_by="StudySubject.position"
    )


class StudySubject(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "study_subjects"

    study_plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    color: Mapped[str] = mapped_column(String(24), default="#6366f1", nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    plan: Mapped["StudyPlan"] = relationship("StudyPlan", back_populates="subjects")
    topics: Mapped[List["StudyTopic"]] = relationship(
        "StudyTopic", back_populates="subject", cascade="all, delete-orphan", order_by="StudyTopic.position"
    )


class StudyTopic(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "study_topics"

    study_plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    chapter: Mapped[str] = mapped_column(String(250), default="General", nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    subtopics: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    dependencies: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    topic_type: Mapped[str] = mapped_column(String(32), default="lesson", nullable=False)
    # lesson | exercise | revision | assignment | project | practice_test
    difficulty: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    actual_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    scheduled_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)  # YYYY-MM-DD
    scheduled_start_time: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)  # HH:MM
    week_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    day_number: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    # pending | in_progress | completed | skipped | rescheduled
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    next_revision_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    revision_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    position: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    subject: Mapped["StudySubject"] = relationship("StudySubject", back_populates="topics")


class StudySession(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "study_sessions"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    study_plan_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("study_plans.id", ondelete="SET NULL"), nullable=True, index=True
    )
    study_topic_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("study_topics.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    scheduled_date: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    start_time: Mapped[str] = mapped_column(String(10), default="09:00", nullable=False)
    duration_minutes: Mapped[int] = mapped_column(Integer, default=45, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="scheduled", nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)


class AIGeneratedPlan(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Audit trail and snapshot of AI chunk processing & generated breakdowns."""

    __tablename__ = "ai_generated_plans"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    study_plan_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=True, index=True
    )
    provider: Mapped[str] = mapped_column(String(32), default="local_heuristic", nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), default="deterministic-outline-v1", nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    input_chars: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    output_summary: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    duplicates_removed: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    missing_topics_recovered: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class StudyResource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Topic-specific learning platform & practice recommendations with verification & history."""

    __tablename__ = "study_resources"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    study_plan_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    study_topic_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("study_topics.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scheduled_date: Mapped[Optional[str]] = mapped_column(String(16), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(250), nullable=False)
    url: Mapped[str] = mapped_column(String(500), nullable=False)
    platform_name: Mapped[str] = mapped_column(String(120), nullable=False)
    resource_type: Mapped[str] = mapped_column(String(32), default="documentation", nullable=False)
    # documentation | course | tutorial | video | practice | project
    pricing_tier: Mapped[str] = mapped_column(String(64), default="Completely Free", nullable=False)
    # Completely Free | Free Course | Free with Optional Paid Features | Freemium | Paid
    is_verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    verification_note: Mapped[str] = mapped_column(String(250), default="Verified platform reference", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    learning_objective: Mapped[str] = mapped_column(Text, default="", nullable=False)
    recommended_practice: Mapped[str] = mapped_column(Text, default="", nullable=False)
    suggested_assignment: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected_outcome: Mapped[str] = mapped_column(Text, default="", nullable=False)
    suggested_tasks: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    is_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_saved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    user_feedback: Mapped[str] = mapped_column(String(64), default="", nullable=False)
