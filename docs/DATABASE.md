# LifeOS Database Documentation

## Schema Overview

LifeOS uses 26 normalized relational tables defined in `backend/app/models/` and mirrored in pure PostgreSQL DDL at `database/schema.sql`.

### Core Tables
1. `users` – Account identity, password hash (`pbkdf2_sha256`), `sync_version`, timestamps.
2. `user_settings` – Morning/evening times, timezone, working/study hours, quiet hours, sound, theme, AI provider config.
3. `push_subscriptions` – Web Push VAPID keys and Android FCM device tokens.
4. `task_categories` – Default and user-defined categories.
5. `task_lists` – Unlimited lists, repeating checklists, archive & soft-delete support.
6. `tasks` – Statuses (`not_started`, `in_progress`, `completed`, `postponed`, `cancelled`), priorities, Eisenhower flags, energy level, tags, dates.
7. `subtasks` – Ordered child checklist items per task.
8. `notes` – Saved study notes and ideas with tags and pinning.
9. `attachments` – Metadata and storage paths for task/note/study attachments.
10. `work_history` – Permanent completion archive; never deleted when tasks are reopened or edited.
11. `reminders` – Independent schedules, repeat intervals, start/end cutoffs, sound, snooze, timezone.
12. `reminder_schedules` – Idempotent occurrence slots (`uq_reminder_occurrence`) preventing duplicate notifications.
13. `notification_logs` – Delivery audit trail (`in_app`, `web_push`, `fcm`, `morning_briefing`, `evening_review`).
14. `study_plans` – Preserved `raw_content`, line count, chunk progress, schedule config, streak.
15. `study_subjects` – Subjects extracted from study documents.
16. `study_topics` – Actionable topics with chapters, subtopics, dependencies, spaced revision dates, and durations.
17. `study_sessions` – Scheduled study session records.
18. `ai_generated_plans` – AI/chunk processing audit trail (`chunk_count`, `duplicates_removed`, `missing_topics_recovered`).
19. `habits` & 20. `habit_logs` – Custom habits, streaks, and daily completion logs.
21. `focus_sessions` – Pomodoro focus & break sessions linked to tasks/topics.
22. `daily_reviews` – Nightly review metrics and 4 reflection answers.
23. `goals` & 24. `achievements` – Long-term goals and milestones.
25. `calendar_events` – Unified calendar blocks for conflict detection.
26. `ai_conversations` – Persistent AI Personal Assistant chat history.

## Migrations

- **PostgreSQL / Supabase**: Run `database/schema.sql` directly or set `DATABASE_URL=postgresql+psycopg://...` and run:
  ```powershell
  cd backend
  .\.venv\Scripts\python.exe -m alembic upgrade head
  ```
