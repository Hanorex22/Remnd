# LifeOS – AI Personal Assistant, Smart Reminder & Study Planner

LifeOS is a full-stack personal productivity operating system combining task management, a server-backed recurring reminder & push notification engine, an AI Study Breakdown Engine for large documents (5,000+ lines, PDF/DOCX/CSV/MD/TXT), Morning Briefings, Evening Completion Reviews, permanent Work History, Calendar with conflict detection, Habits & Goals, Pomodoro Focus Mode, and an AI Personal Assistant.

## Architecture

- **Frontend (`frontend/`)**: Next.js 15 (App Router, React 19, TypeScript, Tailwind CSS v4), installable PWA (`public/manifest.json`, `public/sw.js`), offline mutation queue, and Capacitor Android native bridge (`capacitor.config.ts`).
- **Backend (`backend/`)**: Python FastAPI, SQLAlchemy 2.0, Alembic migrations, APScheduler background worker, `pywebpush` (Web Push VAPID), `firebase-admin` (FCM), `pypdf` / `python-docx` (document parsing), `reportlab` (PDF export).
- **Database (`database/`)**: 26 normalized relational tables supporting PostgreSQL / Supabase (`database/schema.sql`) and local SQLite out of the box.

## Quick Start (Development)

### 1. Environment Variables
Copy `.env.example` to `backend/.env` and review settings. Do **not** commit real API keys.

### 2. Backend Setup
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Open API docs at `http://localhost:8000/docs`.

### 3. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000`.

### 4. Run Automated Tests
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v tests/test_lifeos_e2e.py
```

## Documentation Index

- [API Documentation](docs/API.md)
- [Database Documentation](docs/DATABASE.md)
- [Production Deployment, PWA & Android APK Guide](docs/DEPLOYMENT.md)
- [Testing Report](docs/TESTING_REPORT.md)
- [Troubleshooting Guide](docs/TROUBLESHOOTING.md)
