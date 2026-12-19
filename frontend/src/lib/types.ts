export interface User {
  id: string;
  email: string;
  username: string;
  full_name: string;
  avatar_url?: string | null;
  sync_version: number;
  created_at: string;
}

export interface UserSettings {
  id: string;
  user_id: string;
  morning_briefing_time: string;
  morning_notification_enabled: boolean;
  morning_first_reminder_time: string;
  morning_repeat_enabled: boolean;
  morning_repeat_interval_minutes: number;
  morning_max_attempts: number;
  morning_end_time: string;
  morning_stop_on_ack: boolean;
  morning_acknowledged_date?: string | null;
  morning_opened_date?: string | null;
  evening_review_time: string;
  evening_notification_enabled: boolean;
  evening_repeat_enabled: boolean;
  evening_repeat_interval_minutes: number;
  evening_max_attempts: number;
  evening_end_time: string;
  evening_stop_on_complete: boolean;
  intention_enabled: boolean;
  intention_time: string;
  intention_repeat_enabled: boolean;
  intention_repeat_interval_minutes: number;
  intention_max_attempts: number;
  intention_end_time: string;
  intention_answered_date?: string | null;
  default_reminder_interval_minutes: number;
  timezone: string;
  working_hours_start: string;
  working_hours_end: string;
  study_hours_start: string;
  study_hours_end: string;
  quiet_hours_enabled: boolean;
  quiet_hours_start: string;
  quiet_hours_end: string;
  notification_sound: string;
  notifications_enabled: boolean;
  default_snooze_minutes: number;
  notification_dismissed_retention_days: number;
  notification_read_retention_days: number;
  notification_auto_cleanup_enabled: boolean;
  theme: string;
  accent_color: string;
  language: string;
  high_energy_period: string;
  daily_motivation_enabled: boolean;
  ai_enabled: boolean;
  ai_personalization_enabled: boolean;
  ai_require_confirmation: boolean;
  ai_provider: string;
  ai_model: string;
  ai_custom_base_url?: string | null;
}

export interface TaskCategory {
  id: string;
  name: string;
  color: string;
  icon: string;
  is_default: boolean;
}

export interface TaskList {
  id: string;
  category_id?: string | null;
  name: string;
  description: string;
  color: string;
  is_archived: boolean;
  is_repeating_checklist: boolean;
  repeat_pattern?: string | null;
  sort_order: number;
  created_at: string;
}

export interface Subtask {
  id: string;
  task_id: string;
  title: string;
  is_completed: boolean;
  completed_at?: string | null;
  position: number;
}

export interface Task {
  id: string;
  list_id?: string | null;
  category_id?: string | null;
  study_topic_id?: string | null;
  title: string;
  description: string;
  notes: string;
  status: "not_started" | "in_progress" | "completed" | "postponed" | "cancelled";
  priority: "low" | "medium" | "high" | "urgent";
  is_urgent: boolean;
  is_important: boolean;
  energy_level: "low" | "medium" | "high";
  tags: string[];
  start_date?: string | null;
  due_date?: string | null;
  reminder_time?: string | null;
  estimated_minutes: number;
  actual_minutes: number;
  completed_at?: string | null;
  is_template: boolean;
  position: number;
  deleted_at?: string | null;
  created_at: string;
  updated_at: string;
  subtasks: Subtask[];
}

export interface Reminder {
  id: string;
  task_id?: string | null;
  study_topic_id?: string | null;
  habit_id?: string | null;
  title: string;
  description: string;
  reminder_date: string;
  exact_time: string;
  start_time?: string | null;
  end_time?: string | null;
  repeat_interval_type: string;
  repeat_interval_value: number;
  repeat_frequency_limit?: number | null;
  repeat_weekdays: number[];
  notification_sound: string;
  priority: string;
  notification_type: string;
  snooze_duration_minutes: number;
  auto_repeat: boolean;
  is_active: boolean;
  is_completed: boolean;
  timezone: string;
  next_trigger_at?: string | null;
  last_triggered_at?: string | null;
  snoozed_until?: string | null;
  trigger_count: number;
  created_at: string;
}

export interface NotificationLog {
  id: string;
  reminder_id?: string | null;
  task_id?: string | null;
  channel: string;
  title: string;
  body: string;
  payload: Record<string, unknown>;
  status: string;
  action_taken?: string | null;
  is_read: boolean;
  dismissed_at?: string | null;
  acknowledged_at?: string | null;
  error_message?: string | null;
  delivered_at?: string | null;
  created_at: string;
}

export interface StudyTopic {
  id: string;
  study_plan_id: string;
  subject_id: string;
  chapter: string;
  title: string;
  subtopics: string[];
  dependencies: string[];
  topic_type: string;
  difficulty: string;
  estimated_minutes: number;
  actual_minutes: number;
  scheduled_date?: string | null;
  scheduled_start_time?: string | null;
  week_number: number;
  day_number: number;
  status: string;
  is_completed: boolean;
  completed_at?: string | null;
  next_revision_date?: string | null;
  revision_count: number;
  notes: string;
  position: number;
}

export interface StudySubject {
  id: string;
  name: string;
  color: string;
  priority: string;
  position: number;
  topics: StudyTopic[];
}

export interface StudyPlan {
  id: string;
  title: string;
  description: string;
  source_type: string;
  source_filename?: string | null;
  raw_content: string;
  line_count: number;
  start_date: string;
  target_completion_date?: string | null;
  available_hours_per_day: number;
  study_days: number[];
  preferred_study_times: string[];
  break_duration_minutes: number;
  weekly_revision_days: number[];
  exam_dates: Array<Record<string, string>>;
  priority_subjects: string[];
  daily_task_limit: number;
  processing_status: string;
  processing_progress: number;
  total_chunks: number;
  processed_chunks: number;
  streak_days: number;
  last_studied_date?: string | null;
  created_at: string;
  subjects: StudySubject[];
}

export interface Habit {
  id: string;
  title: string;
  description: string;
  frequency: string;
  schedule_days: number[];
  target_per_period: number;
  reminder_time?: string | null;
  color: string;
  current_streak: number;
  best_streak: number;
  is_active: boolean;
  completed_dates?: string[];
  created_at: string;
}

export interface Goal {
  id: string;
  title: string;
  description: string;
  category: string;
  target_date?: string | null;
  target_value: number;
  current_value: number;
  unit: string;
  status: string;
  created_at: string;
}

export interface FocusSession {
  id: string;
  task_id?: string | null;
  study_topic_id?: string | null;
  session_type: string;
  planned_minutes: number;
  actual_minutes: number;
  started_at: string;
  ended_at?: string | null;
  status: string;
  notes: string;
}

export interface Note {
  id: string;
  category_id?: string | null;
  study_topic_id?: string | null;
  title: string;
  content: string;
  tags: string[];
  is_pinned: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkHistoryEntry {
  id: string;
  task_id?: string | null;
  study_topic_id?: string | null;
  focus_session_id?: string | null;
  task_name: string;
  description: string;
  category_name: string;
  original_scheduled_date?: string | null;
  actual_completion_date: string;
  start_time?: string | null;
  completion_time: string;
  time_spent_minutes: number;
  notes: string;
  related_study_topic?: string | null;
  completion_status: string;
  achievement_details: string;
  created_at: string;
}

export interface CalendarEvent {
  id: string;
  task_id?: string | null;
  study_topic_id?: string | null;
  title: string;
  description: string;
  category: string;
  color: string;
  start_at: string;
  end_at: string;
  all_day: boolean;
  location: string;
}
