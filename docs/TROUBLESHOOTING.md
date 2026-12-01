# LifeOS Troubleshooting Guide

## 1. Windows Application Control / DLL Blocked in Python Virtual Environment
- **Symptom**: `ImportError: DLL load failed while importing _util_cy` or `alembic.exe failed to run: An Application Control policy has blocked this file`.
- **Cause**: Windows Smart App Control / WDAC blocks unsigned `.pyd` or `.exe` shims.
- **Fix**:
  - Pin `sqlalchemy>=2.0.35,<2.1.0` and install pure Python if needed (`--no-binary sqlalchemy`).
  - Always invoke tools via the signed Python executable: `.\.venv\Scripts\python.exe -m alembic ...`, `.\.venv\Scripts\python.exe -m uvicorn ...`, `.\.venv\Scripts\python.exe -m pytest ...`.

## 2. Notifications Not Appearing in Browser
- Check **Notification Center** -> Push Permission status; click **Enable**.
- Verify **Settings -> Notifications Enabled** is checked and **Quiet Hours** is not currently active.
- Ensure the backend APScheduler is running (`SCHEDULER_ENABLED=true`).

## 3. Study Breakdown Uses Built-In Engine Instead of OpenAI/Gemini
- Ensure `OPENAI_API_KEY` (or `GEMINI_API_KEY`) is set in `backend/.env` and **Settings -> AI Provider** is set to `openai` or `gemini`.
- When offline or without an API key, LifeOS automatically falls back to its deterministic structural parser so no study document is ever rejected or lost.

## 4. CORS Errors Between Frontend and Backend
- Confirm `LIFEOS_CORS_ORIGINS` in `backend/.env` includes `http://localhost:3000` (and your production domain or `capacitor://localhost`).
