# LifeOS API Documentation

Base URL: `/api/v1` (Interactive OpenAPI/Swagger UI available at `/docs` and ReDoc at `/redoc`).

All endpoints except `/auth/register`, `/auth/login`, `/auth/refresh`, `/health`, and `/notifications/vapid-key` require `Authorization: Bearer <access_token>`.

## Authentication (`/auth`)
- `POST /auth/register` – Create user account, seed default categories, Inbox list, and settings.
- `POST /auth/login` – Authenticate and return `access_token` + `refresh_token`.
- `POST /auth/refresh` – Exchange `refresh_token` for new tokens.
- `GET /auth/me` / `PATCH /auth/me` – Read or update user profile.
- `POST /auth/change-password` – Verify current password and update hash.

## Settings & Backup (`/settings`)
- `GET /settings` / `PATCH /settings` – Read or persist all 17 user preference groups.
- `GET /settings/backup/export` – Export full JSON backup.
- `POST /settings/backup/restore` – Restore lists, tasks, notes, and habits from backup JSON.

## Tasks, Lists, Subtasks & Attachments (`/tasks`, `/lists`, `/categories`)
- `GET /categories`, `POST /categories` – Default & custom categories.
- `GET /lists`, `POST /lists`, `PATCH /lists/{id}`, `DELETE /lists/{id}` – Unlimited lists & archive support.
- `POST /lists/{id}/reset-checklist` – Reset repeating checklist items.
- `GET /tasks` – Paginated search/filter/sort (`page`, `page_size`, `list_id`, `category_id`, `status`, `priority`, `search`, `sort_by`, `include_deleted`).
- `GET /tasks/eisenhower` – Urgent/Important 4-quadrant view.
- `POST /tasks`, `PATCH /tasks/{id}`, `POST /tasks/{id}/duplicate`, `DELETE /tasks/{id}`, `POST /tasks/{id}/restore`.
- `POST /tasks/{id}/subtasks`, `PATCH /subtasks/{id}`.
- `POST /tasks/{id}/attachments`, `GET /attachments/{id}`.

## Smart Reminders & Notifications (`/reminders`, `/notifications`)
- `GET /reminders`, `POST /reminders`, `PATCH /reminders/{id}`, `DELETE /reminders/{id}`.
- `GET /reminders/{id}/preview` – Preview exact upcoming trigger timestamps.
- `POST /reminders/{id}/action` – Execute `complete`, `snooze`, `remind_again`, or `dismiss`.
- `POST /reminders/process-due` – Trigger due reminder sweep.
- `GET /notifications/vapid-key`, `POST /notifications/subscribe`, `GET /notifications/logs`, `POST /notifications/logs/{id}/read`, `POST /notifications/logs/read-all`.

## Study Planner & AI Study Breakdown (`/study`)
- `GET /study/plans`, `GET /study/plans/{id}`, `POST /study/plans`, `POST /study/plans/upload`.
- `POST /study/plans/{id}/reschedule` – Reschedule incomplete topics without modifying `raw_content`.
- `PATCH /study/topics/{id}` – Edit topic or mark completed (logs Work History, updates streak, schedules spaced revision).
- `GET /study/plans/{id}/export/pdf` & `GET /study/plans/{id}/export/ics`.

## Morning Briefing, Evening Review & Work History (`/briefings`, `/work-history`)
- `GET /briefings/morning`, `POST /briefings/morning/dispatch`.
- `GET /briefings/evening`, `POST /briefings/evening/submit`, `POST /briefings/evening/next-day-action`.
- `GET /work-history`, `POST /work-history/reopen/{task_id}`, `GET /work-history/export/csv`.

## Calendar, Habits, Goals, Focus, Notes, AI Assistant & Reports
- `GET/POST/PATCH/DELETE /calendar/events`, `POST /calendar/check-conflicts`.
- `GET/POST/PATCH/DELETE /habits`, `POST /habits/{id}/log`.
- `GET/POST/PATCH /goals`.
- `GET /focus/sessions`, `POST /focus/start`, `POST /focus/{id}/finish`.
- `GET/POST/PATCH/DELETE /notes`.
- `GET /assistant/history`, `POST /assistant/chat`, `POST /assistant/parse-nl`.
- `GET /scheduler/recommendations`, `GET /reports/analytics`, `GET /search?q=...`, `GET /sync/status`.
