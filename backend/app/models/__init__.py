"""Export all ORM models so SQLAlchemy metadata discovers every table."""

from app.models.life import (
    AIConversation,
    Achievement,
    CalendarEvent,
    DailyReview,
    FocusSession,
    Goal,
    Habit,
    HabitLog,
)
from app.models.reminders import NotificationLog, Reminder, ReminderSchedule
from app.models.study import AIGeneratedPlan, StudyPlan, StudySession, StudySubject, StudyTopic
from app.models.tasks import (
    Attachment,
    Note,
    Subtask,
    Task,
    TaskCategory,
    TaskList,
    WorkHistory,
)
from app.models.user import PushSubscription, User, UserSettings

__all__ = [
    "User",
    "UserSettings",
    "PushSubscription",
    "TaskCategory",
    "TaskList",
    "Task",
    "Subtask",
    "Note",
    "Attachment",
    "WorkHistory",
    "Reminder",
    "ReminderSchedule",
    "NotificationLog",
    "StudyPlan",
    "StudySubject",
    "StudyTopic",
    "StudySession",
    "AIGeneratedPlan",
    "Habit",
    "HabitLog",
    "FocusSession",
    "DailyReview",
    "Goal",
    "Achievement",
    "CalendarEvent",
    "AIConversation",
]
