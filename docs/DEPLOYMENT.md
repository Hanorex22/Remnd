# Production Deployment, PWA & Android APK Guide

## 1. Production Backend Deployment (FastAPI + PostgreSQL)

1. Provision a PostgreSQL database (e.g., Supabase Postgres) and set `DATABASE_URL` in `backend/.env`.
2. Generate strong secrets:
   - `LIFEOS_SECRET_KEY`: 64+ random hex characters.
   - Generate VAPID keys for Web Push:
     ```powershell
     python -c "from py_vapid import Vapid; v=Vapid(); v.generate_keys(); print('PRIVATE:', v.private_key); print('PUBLIC:', v.public_key)"
     ```
3. Run database migrations:
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m alembic upgrade head
   ```
4. Start production ASGI server:
   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
   ```
   *(Keep `--workers 1` or run APScheduler in a dedicated worker process so reminders are not evaluated concurrently by multiple workers.)*

## 2. Production Frontend & Installable PWA

1. Configure `frontend/.env.local` with your production `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_VAPID_PUBLIC_KEY`.
2. Build and start:
   ```powershell
   cd frontend
   npm run build
   npm run start
   ```
3. **Installing PWA**:
   - Open the site in Chrome/Edge (Desktop or Android) or Safari (iOS).
   - Click the **Install LifeOS** icon in the address bar (or **Add to Home Screen** on mobile).
   - Grant Notification permissions in **Settings -> Request Push Permission** or the **Notification Center**.

## 3. Android APK Build (Capacitor)

Prerequisites: Android Studio + Android SDK + JDK 17+.

1. Build static Capacitor bundle and initialize Android project:
   ```powershell
   cd frontend
   set CAPACITOR_BUILD=true
   npm run build
   npx cap add android
   npx cap sync android
   ```
2. Configure Android permissions in `android/app/src/main/AndroidManifest.xml`:
   - `POST_NOTIFICATIONS`
   - `SCHEDULE_EXACT_ALARM` / `USE_EXACT_ALARM`
   - `RECEIVE_BOOT_COMPLETED`
3. Place `google-services.json` from Firebase Console into `android/app/` for Firebase Cloud Messaging (FCM), and set `FIREBASE_CREDENTIALS_PATH` on the backend.
4. Build APK:
   ```powershell
   npx cap open android
   # Or via Gradle:
   cd android && .\gradlew assembleDebug
   ```
