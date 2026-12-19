-- =============================================================================
-- LifeOS – PostgreSQL / Supabase Production Schema
-- 26 normalized relational tables with Primary Keys, Foreign Keys, Indexes,
-- Timestamps, Soft-Deletion columns, and User-Level Isolation.
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE IF NOT EXISTS users (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    email VARCHAR(255) NOT NULL UNIQUE,
    username VARCHAR(100) NOT NULL,
    full_name VARCHAR(150) NOT NULL DEFAULT '',
    password_hash VARCHAR(255) NOT NULL,
    avatar_url VARCHAR(500),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    sync_version INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS user_settings (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    morning_briefing_time VARCHAR(10) NOT NULL DEFAULT '06:00',
    morning_notification_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    morning_first_reminder_time VARCHAR(10) NOT NULL DEFAULT '06:00',
    morning_repeat_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    morning_repeat_interval_minutes INTEGER NOT NULL DEFAULT 15,
    morning_max_attempts INTEGER NOT NULL DEFAULT 4,
    morning_end_time VARCHAR(10) NOT NULL DEFAULT '08:00',
    morning_stop_on_ack BOOLEAN NOT NULL DEFAULT TRUE,
    morning_acknowledged_date VARCHAR(16),
    morning_opened_date VARCHAR(16),
    evening_review_time VARCHAR(10) NOT NULL DEFAULT '21:00',
    evening_notification_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    evening_repeat_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    evening_repeat_interval_minutes INTEGER NOT NULL DEFAULT 15,
    evening_max_attempts INTEGER NOT NULL DEFAULT 4,
    evening_end_time VARCHAR(10) NOT NULL DEFAULT '23:00',
    evening_stop_on_complete BOOLEAN NOT NULL DEFAULT TRUE,
    intention_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    intention_time VARCHAR(10) NOT NULL DEFAULT '06:15',
    intention_repeat_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    intention_repeat_interval_minutes INTEGER NOT NULL DEFAULT 15,
    intention_max_attempts INTEGER NOT NULL DEFAULT 3,
    intention_end_time VARCHAR(10) NOT NULL DEFAULT '08:30',
    intention_answered_date VARCHAR(16),
    default_reminder_interval_minutes INTEGER NOT NULL DEFAULT 30,
    timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata',
    working_hours_start VARCHAR(10) NOT NULL DEFAULT '09:00',
    working_hours_end VARCHAR(10) NOT NULL DEFAULT '18:00',
    study_hours_start VARCHAR(10) NOT NULL DEFAULT '07:00',
    study_hours_end VARCHAR(10) NOT NULL DEFAULT '22:00',
    quiet_hours_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    quiet_hours_start VARCHAR(10) NOT NULL DEFAULT '23:00',
    quiet_hours_end VARCHAR(10) NOT NULL DEFAULT '05:30',
    notification_sound VARCHAR(64) NOT NULL DEFAULT 'chime',
    notifications_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    default_snooze_minutes INTEGER NOT NULL DEFAULT 10,
    notification_dismissed_retention_days INTEGER NOT NULL DEFAULT 7,
    notification_read_retention_days INTEGER NOT NULL DEFAULT 30,
    notification_auto_cleanup_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    theme VARCHAR(32) NOT NULL DEFAULT 'dark',
    accent_color VARCHAR(32) NOT NULL DEFAULT 'indigo',
    language VARCHAR(16) NOT NULL DEFAULT 'en',
    high_energy_period VARCHAR(32) NOT NULL DEFAULT 'morning',
    daily_motivation_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ai_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ai_personalization_enabled BOOLEAN NOT NULL DEFAULT TRUE,
    ai_require_confirmation BOOLEAN NOT NULL DEFAULT TRUE,
    ai_provider VARCHAR(32) NOT NULL DEFAULT 'local_heuristic',
    ai_model VARCHAR(64) NOT NULL DEFAULT 'gpt-4o-mini',
    ai_custom_base_url VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS push_subscriptions (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    platform VARCHAR(24) NOT NULL DEFAULT 'web',
    endpoint TEXT NOT NULL,
    p256dh TEXT,
    auth_key TEXT,
    fcm_token TEXT,
    device_label VARCHAR(120) NOT NULL DEFAULT 'Browser',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_push_user_endpoint UNIQUE (user_id, endpoint)
);

CREATE TABLE IF NOT EXISTS task_categories (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(80) NOT NULL,
    color VARCHAR(24) NOT NULL DEFAULT '#6366f1',
    icon VARCHAR(40) NOT NULL DEFAULT 'folder',
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS task_lists (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id VARCHAR(36) REFERENCES task_categories(id) ON DELETE SET NULL,
    name VARCHAR(150) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    color VARCHAR(24) NOT NULL DEFAULT '#6366f1',
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    is_repeating_checklist BOOLEAN NOT NULL DEFAULT FALSE,
    repeat_pattern VARCHAR(40),
    sort_order INTEGER NOT NULL DEFAULT 0,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS study_plans (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(250) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    source_type VARCHAR(24) NOT NULL DEFAULT 'text',
    source_filename VARCHAR(255),
    raw_content TEXT NOT NULL,
    line_count INTEGER NOT NULL DEFAULT 0,
    start_date VARCHAR(16) NOT NULL,
    target_completion_date VARCHAR(16),
    available_hours_per_day DOUBLE PRECISION NOT NULL DEFAULT 3.0,
    study_days JSONB NOT NULL DEFAULT '[0,1,2,3,4,5,6]'::jsonb,
    preferred_study_times JSONB NOT NULL DEFAULT '["08:00","16:00"]'::jsonb,
    break_duration_minutes INTEGER NOT NULL DEFAULT 10,
    weekly_revision_days JSONB NOT NULL DEFAULT '[6]'::jsonb,
    exam_dates JSONB NOT NULL DEFAULT '[]'::jsonb,
    priority_subjects JSONB NOT NULL DEFAULT '[]'::jsonb,
    daily_task_limit INTEGER NOT NULL DEFAULT 5,
    processing_status VARCHAR(24) NOT NULL DEFAULT 'completed',
    processing_progress INTEGER NOT NULL DEFAULT 100,
    total_chunks INTEGER NOT NULL DEFAULT 1,
    processed_chunks INTEGER NOT NULL DEFAULT 1,
    processing_error TEXT,
    streak_days INTEGER NOT NULL DEFAULT 0,
    last_studied_date VARCHAR(16),
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS study_subjects (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    study_plan_id VARCHAR(36) NOT NULL REFERENCES study_plans(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name VARCHAR(200) NOT NULL,
    color VARCHAR(24) NOT NULL DEFAULT '#6366f1',
    priority VARCHAR(16) NOT NULL DEFAULT 'medium',
    position INTEGER NOT NULL DEFAULT 0,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS study_topics (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    study_plan_id VARCHAR(36) NOT NULL REFERENCES study_plans(id) ON DELETE CASCADE,
    subject_id VARCHAR(36) NOT NULL REFERENCES study_subjects(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    chapter VARCHAR(250) NOT NULL DEFAULT 'General',
    title VARCHAR(300) NOT NULL,
    subtopics JSONB NOT NULL DEFAULT '[]'::jsonb,
    dependencies JSONB NOT NULL DEFAULT '[]'::jsonb,
    topic_type VARCHAR(32) NOT NULL DEFAULT 'lesson',
    difficulty VARCHAR(16) NOT NULL DEFAULT 'medium',
    estimated_minutes INTEGER NOT NULL DEFAULT 45,
    actual_minutes INTEGER NOT NULL DEFAULT 0,
    scheduled_date VARCHAR(16),
    scheduled_start_time VARCHAR(10),
    week_number INTEGER NOT NULL DEFAULT 1,
    day_number INTEGER NOT NULL DEFAULT 1,
    status VARCHAR(24) NOT NULL DEFAULT 'pending',
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    completed_at TIMESTAMPTZ,
    next_revision_date VARCHAR(16),
    revision_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    position INTEGER NOT NULL DEFAULT 0,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS study_sessions (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    study_plan_id VARCHAR(36) REFERENCES study_plans(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    title VARCHAR(250) NOT NULL,
    scheduled_date VARCHAR(16) NOT NULL,
    start_time VARCHAR(10) NOT NULL DEFAULT '09:00',
    duration_minutes INTEGER NOT NULL DEFAULT 45,
    status VARCHAR(24) NOT NULL DEFAULT 'scheduled',
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_generated_plans (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    study_plan_id VARCHAR(36) REFERENCES study_plans(id) ON DELETE CASCADE,
    provider VARCHAR(32) NOT NULL DEFAULT 'local_heuristic',
    model_name VARCHAR(64) NOT NULL DEFAULT 'deterministic-outline-v1',
    chunk_count INTEGER NOT NULL DEFAULT 1,
    input_chars INTEGER NOT NULL DEFAULT 0,
    output_summary JSONB NOT NULL DEFAULT '{}'::jsonb,
    duplicates_removed INTEGER NOT NULL DEFAULT 0,
    missing_topics_recovered INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tasks (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    list_id VARCHAR(36) REFERENCES task_lists(id) ON DELETE SET NULL,
    category_id VARCHAR(36) REFERENCES task_categories(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    title VARCHAR(300) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    notes TEXT NOT NULL DEFAULT '',
    status VARCHAR(24) NOT NULL DEFAULT 'not_started',
    priority VARCHAR(16) NOT NULL DEFAULT 'medium',
    is_urgent BOOLEAN NOT NULL DEFAULT FALSE,
    is_important BOOLEAN NOT NULL DEFAULT FALSE,
    energy_level VARCHAR(16) NOT NULL DEFAULT 'medium',
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    start_date TIMESTAMPTZ,
    due_date TIMESTAMPTZ,
    reminder_time TIMESTAMPTZ,
    estimated_minutes INTEGER NOT NULL DEFAULT 30,
    actual_minutes INTEGER NOT NULL DEFAULT 0,
    completed_at TIMESTAMPTZ,
    is_template BOOLEAN NOT NULL DEFAULT FALSE,
    position INTEGER NOT NULL DEFAULT 0,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS subtasks (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    task_id VARCHAR(36) NOT NULL REFERENCES tasks(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(300) NOT NULL,
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    completed_at TIMESTAMPTZ,
    position INTEGER NOT NULL DEFAULT 0,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS note_folders (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    parent_id VARCHAR(36) REFERENCES note_folders(id) ON DELETE SET NULL,
    name VARCHAR(120) NOT NULL,
    color VARCHAR(24) NOT NULL DEFAULT '#6366f1',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS notes (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category_id VARCHAR(36) REFERENCES task_categories(id) ON DELETE SET NULL,
    folder_id VARCHAR(36) REFERENCES note_folders(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    title VARCHAR(250) NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    content_html TEXT NOT NULL DEFAULT '',
    editor_mode VARCHAR(16) NOT NULL DEFAULT 'rich',
    tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_pinned BOOLEAN NOT NULL DEFAULT FALSE,
    is_favorite BOOLEAN NOT NULL DEFAULT FALSE,
    is_archived BOOLEAN NOT NULL DEFAULT FALSE,
    is_quick_draft BOOLEAN NOT NULL DEFAULT FALSE,
    word_count INTEGER NOT NULL DEFAULT 0,
    char_count INTEGER NOT NULL DEFAULT 0,
    version_history JSONB NOT NULL DEFAULT '[]'::jsonb,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS attachments (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE SET NULL,
    note_id VARCHAR(36) REFERENCES notes(id) ON DELETE SET NULL,
    study_plan_id VARCHAR(36) REFERENCES study_plans(id) ON DELETE SET NULL,
    file_name VARCHAR(255) NOT NULL,
    mime_type VARCHAR(120) NOT NULL,
    size_bytes INTEGER NOT NULL DEFAULT 0,
    storage_path VARCHAR(500) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS habits (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    frequency VARCHAR(24) NOT NULL DEFAULT 'daily',
    schedule_days JSONB NOT NULL DEFAULT '[0,1,2,3,4,5,6]'::jsonb,
    target_per_period INTEGER NOT NULL DEFAULT 1,
    reminder_time VARCHAR(10),
    color VARCHAR(24) NOT NULL DEFAULT '#10b981',
    current_streak INTEGER NOT NULL DEFAULT 0,
    best_streak INTEGER NOT NULL DEFAULT 0,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS habit_logs (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    habit_id VARCHAR(36) NOT NULL REFERENCES habits(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    log_date VARCHAR(16) NOT NULL,
    completed BOOLEAN NOT NULL DEFAULT TRUE,
    count INTEGER NOT NULL DEFAULT 1,
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS focus_sessions (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    session_type VARCHAR(24) NOT NULL DEFAULT 'focus',
    planned_minutes INTEGER NOT NULL DEFAULT 25,
    actual_minutes INTEGER NOT NULL DEFAULT 0,
    started_at TIMESTAMPTZ NOT NULL,
    ended_at TIMESTAMPTZ,
    status VARCHAR(24) NOT NULL DEFAULT 'active',
    notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS work_history (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    focus_session_id VARCHAR(36) REFERENCES focus_sessions(id) ON DELETE SET NULL,
    task_name VARCHAR(300) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category_name VARCHAR(80) NOT NULL DEFAULT 'General',
    original_scheduled_date TIMESTAMPTZ,
    actual_completion_date TIMESTAMPTZ NOT NULL,
    start_time TIMESTAMPTZ,
    completion_time TIMESTAMPTZ NOT NULL,
    time_spent_minutes INTEGER NOT NULL DEFAULT 0,
    notes TEXT NOT NULL DEFAULT '',
    attachments_meta JSONB NOT NULL DEFAULT '[]'::jsonb,
    related_study_topic VARCHAR(250),
    completion_status VARCHAR(32) NOT NULL DEFAULT 'completed',
    achievement_details TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reminders (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    habit_id VARCHAR(36) REFERENCES habits(id) ON DELETE SET NULL,
    note_id VARCHAR(36) REFERENCES notes(id) ON DELETE SET NULL,
    title VARCHAR(250) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    reminder_date VARCHAR(16) NOT NULL,
    exact_time VARCHAR(10) NOT NULL,
    start_time VARCHAR(10),
    end_time VARCHAR(10),
    repeat_interval_type VARCHAR(24) NOT NULL DEFAULT 'none',
    repeat_interval_value INTEGER NOT NULL DEFAULT 0,
    repeat_frequency_limit INTEGER,
    repeat_weekdays JSONB NOT NULL DEFAULT '[]'::jsonb,
    custom_cron VARCHAR(80),
    notification_sound VARCHAR(64) NOT NULL DEFAULT 'chime',
    priority VARCHAR(16) NOT NULL DEFAULT 'medium',
    notification_type VARCHAR(32) NOT NULL DEFAULT 'push_and_inapp',
    snooze_duration_minutes INTEGER NOT NULL DEFAULT 10,
    auto_repeat BOOLEAN NOT NULL DEFAULT TRUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    timezone VARCHAR(64) NOT NULL DEFAULT 'Asia/Kolkata',
    next_trigger_at TIMESTAMPTZ,
    last_triggered_at TIMESTAMPTZ,
    snoozed_until TIMESTAMPTZ,
    trigger_count INTEGER NOT NULL DEFAULT 0,
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS reminder_schedules (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    reminder_id VARCHAR(36) NOT NULL REFERENCES reminders(id) ON DELETE CASCADE,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    scheduled_for TIMESTAMPTZ NOT NULL,
    idempotency_key VARCHAR(128) NOT NULL,
    status VARCHAR(32) NOT NULL DEFAULT 'pending',
    retry_count INTEGER NOT NULL DEFAULT 0,
    fired_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_reminder_occurrence UNIQUE (reminder_id, idempotency_key)
);

CREATE TABLE IF NOT EXISTS notification_logs (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    reminder_id VARCHAR(36) REFERENCES reminders(id) ON DELETE SET NULL,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE SET NULL,
    channel VARCHAR(32) NOT NULL DEFAULT 'in_app',
    title VARCHAR(250) NOT NULL,
    body TEXT NOT NULL DEFAULT '',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    status VARCHAR(24) NOT NULL DEFAULT 'delivered',
    action_taken VARCHAR(32),
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    dedup_key VARCHAR(160),
    dismissed_at TIMESTAMPTZ,
    acknowledged_at TIMESTAMPTZ,
    error_message TEXT,
    delivered_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS daily_reviews (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    review_date VARCHAR(16) NOT NULL,
    total_planned INTEGER NOT NULL DEFAULT 0,
    completed_count INTEGER NOT NULL DEFAULT 0,
    incomplete_count INTEGER NOT NULL DEFAULT 0,
    partial_count INTEGER NOT NULL DEFAULT 0,
    completion_percentage INTEGER NOT NULL DEFAULT 0,
    total_study_minutes INTEGER NOT NULL DEFAULT 0,
    focus_sessions_count INTEGER NOT NULL DEFAULT 0,
    habits_completed_count INTEGER NOT NULL DEFAULT 0,
    accomplishments TEXT NOT NULL DEFAULT '',
    difficulties TEXT NOT NULL DEFAULT '',
    improvements TEXT NOT NULL DEFAULT '',
    carry_forward_notes TEXT NOT NULL DEFAULT '',
    activity_statuses JSONB NOT NULL DEFAULT '[]'::jsonb,
    checkpoint_answers JSONB NOT NULL DEFAULT '{}'::jsonb,
    carry_forward_selections JSONB NOT NULL DEFAULT '[]'::jsonb,
    approved_next_day_schedule JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS goals (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title VARCHAR(250) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category VARCHAR(64) NOT NULL DEFAULT 'Personal',
    target_date VARCHAR(16),
    target_value INTEGER NOT NULL DEFAULT 100,
    current_value INTEGER NOT NULL DEFAULT 0,
    unit VARCHAR(32) NOT NULL DEFAULT '%',
    status VARCHAR(24) NOT NULL DEFAULT 'active',
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS achievements (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    code VARCHAR(64) NOT NULL,
    title VARCHAR(200) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    earned_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS calendar_events (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    task_id VARCHAR(36) REFERENCES tasks(id) ON DELETE SET NULL,
    study_topic_id VARCHAR(36) REFERENCES study_topics(id) ON DELETE SET NULL,
    title VARCHAR(250) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    category VARCHAR(40) NOT NULL DEFAULT 'personal',
    color VARCHAR(24) NOT NULL DEFAULT '#6366f1',
    start_at TIMESTAMPTZ NOT NULL,
    end_at TIMESTAMPTZ NOT NULL,
    all_day BOOLEAN NOT NULL DEFAULT FALSE,
    location VARCHAR(200) NOT NULL DEFAULT '',
    deleted_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS ai_conversations (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_id VARCHAR(64) NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    actions_taken JSONB NOT NULL DEFAULT '[]'::jsonb,
    pending_confirmation JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS study_resources (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    study_plan_id VARCHAR(36) NOT NULL REFERENCES study_plans(id) ON DELETE CASCADE,
    study_topic_id VARCHAR(36) NOT NULL REFERENCES study_topics(id) ON DELETE CASCADE,
    scheduled_date VARCHAR(16),
    title VARCHAR(250) NOT NULL,
    url VARCHAR(500) NOT NULL,
    platform_name VARCHAR(120) NOT NULL,
    resource_type VARCHAR(32) NOT NULL DEFAULT 'documentation',
    pricing_tier VARCHAR(64) NOT NULL DEFAULT 'Completely Free',
    is_verified BOOLEAN NOT NULL DEFAULT TRUE,
    verification_note VARCHAR(250) NOT NULL DEFAULT 'Verified reference platform',
    estimated_minutes INTEGER NOT NULL DEFAULT 30,
    learning_objective TEXT NOT NULL DEFAULT '',
    recommended_practice TEXT NOT NULL DEFAULT '',
    suggested_assignment TEXT NOT NULL DEFAULT '',
    expected_outcome TEXT NOT NULL DEFAULT '',
    suggested_tasks JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_completed BOOLEAN NOT NULL DEFAULT FALSE,
    is_saved BOOLEAN NOT NULL DEFAULT FALSE,
    user_feedback VARCHAR(64) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS daily_intentions (
    id VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    intention_date VARCHAR(16) NOT NULL,
    raw_text TEXT NOT NULL DEFAULT '',
    status VARCHAR(24) NOT NULL DEFAULT 'saved',
    goals JSONB NOT NULL DEFAULT '[]'::jsonb,
    completion_percentage INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Performance Indexes
CREATE INDEX IF NOT EXISTS idx_tasks_user_status ON tasks(user_id, status) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(user_id, due_date);
CREATE INDEX IF NOT EXISTS idx_reminders_trigger ON reminders(is_active, is_completed, next_trigger_at) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_work_history_user_date ON work_history(user_id, actual_completion_date DESC);
CREATE INDEX IF NOT EXISTS idx_study_topics_plan_date ON study_topics(study_plan_id, scheduled_date);
CREATE INDEX IF NOT EXISTS idx_study_resources_topic ON study_resources(study_plan_id, study_topic_id, scheduled_date);
CREATE INDEX IF NOT EXISTS idx_daily_intentions_user_date ON daily_intentions(user_id, intention_date);
CREATE INDEX IF NOT EXISTS idx_calendar_events_range ON calendar_events(user_id, start_at, end_at) WHERE deleted_at IS NULL;
CREATE INDEX IF NOT EXISTS idx_notification_logs_user_unread ON notification_logs(user_id, is_read, created_at DESC);
