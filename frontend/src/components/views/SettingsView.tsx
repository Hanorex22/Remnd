"use client";

import React, { useState } from "react";
import { Settings as SettingsIcon, Save, Download, Upload, Shield, Bell, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { requestNotificationPermission } from "@/lib/notifications";
import type { User, UserSettings } from "@/lib/types";

interface SettingsViewProps {
  user: User;
  settings: UserSettings;
  onUpdated: () => void;
  onOpenRecycleBin?: () => void;
}

export function SettingsView({ user, settings, onUpdated, onOpenRecycleBin }: SettingsViewProps) {
  const [form, setForm] = useState<UserSettings>(settings);
  const [fullName, setFullName] = useState(user.full_name);
  const [username, setUsername] = useState(user.username);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [statusMsg, setStatusMsg] = useState("");

  const saveAll = async (e: React.FormEvent) => {
    e.preventDefault();
    await Promise.all([
      apiFetch("/auth/me", {
        method: "PATCH",
        body: JSON.stringify({ full_name: fullName, username }),
      }),
      apiFetch("/settings", {
        method: "PATCH",
        body: JSON.stringify({
          morning_briefing_time: form.morning_briefing_time,
          morning_notification_enabled: form.morning_notification_enabled,
          morning_first_reminder_time: form.morning_first_reminder_time,
          morning_repeat_enabled: form.morning_repeat_enabled,
          morning_repeat_interval_minutes: form.morning_repeat_interval_minutes,
          morning_max_attempts: form.morning_max_attempts,
          morning_end_time: form.morning_end_time,
          morning_stop_on_ack: form.morning_stop_on_ack,
          evening_review_time: form.evening_review_time,
          evening_notification_enabled: form.evening_notification_enabled,
          evening_repeat_enabled: form.evening_repeat_enabled,
          evening_repeat_interval_minutes: form.evening_repeat_interval_minutes,
          evening_max_attempts: form.evening_max_attempts,
          evening_end_time: form.evening_end_time,
          evening_stop_on_complete: form.evening_stop_on_complete,
          intention_enabled: form.intention_enabled,
          intention_time: form.intention_time,
          intention_repeat_enabled: form.intention_repeat_enabled,
          intention_repeat_interval_minutes: form.intention_repeat_interval_minutes,
          intention_max_attempts: form.intention_max_attempts,
          intention_end_time: form.intention_end_time,
          default_reminder_interval_minutes: form.default_reminder_interval_minutes,
          timezone: form.timezone,
          working_hours_start: form.working_hours_start,
          working_hours_end: form.working_hours_end,
          study_hours_start: form.study_hours_start,
          study_hours_end: form.study_hours_end,
          quiet_hours_enabled: form.quiet_hours_enabled,
          quiet_hours_start: form.quiet_hours_start,
          quiet_hours_end: form.quiet_hours_end,
          notification_sound: form.notification_sound,
          notifications_enabled: form.notifications_enabled,
          default_snooze_minutes: form.default_snooze_minutes,
          notification_dismissed_retention_days: form.notification_dismissed_retention_days,
          notification_read_retention_days: form.notification_read_retention_days,
          notification_auto_cleanup_enabled: form.notification_auto_cleanup_enabled,
          theme: form.theme,
          accent_color: form.accent_color,
          language: form.language,
          high_energy_period: form.high_energy_period,
          daily_motivation_enabled: form.daily_motivation_enabled,
          ai_enabled: form.ai_enabled,
          ai_personalization_enabled: form.ai_personalization_enabled,
          ai_require_confirmation: form.ai_require_confirmation,
          ai_provider: form.ai_provider,
          ai_model: form.ai_model,
          ai_custom_base_url: form.ai_custom_base_url,
        }),
      }),
    ]);
    setStatusMsg("All settings saved and persisted.");
    onUpdated();
  };

  const changePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    await apiFetch("/auth/change-password", {
      method: "POST",
      body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
    });
    setCurrentPassword("");
    setNewPassword("");
    setStatusMsg("Password updated securely.");
  };

  const exportBackup = async () => {
    const data = await apiFetch<Record<string, unknown>>("/settings/backup/export");
    const blob = new Blob([JSON.stringify(data, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `lifeos-backup-${new Date().toISOString().slice(0, 10)}.json`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const importBackup = async (file: File) => {
    const text = await file.text();
    const parsed = JSON.parse(text);
    await apiFetch("/settings/backup/restore", {
      method: "POST",
      body: JSON.stringify(parsed),
    });
    setStatusMsg("Backup restored successfully.");
    onUpdated();
  };

  return (
    <div className="space-y-6 max-w-4xl">
      <div className="card-surface p-6 flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <SettingsIcon className="w-5 h-5 text-indigo-400" />
          <div>
            <h2 className="font-semibold text-base">Application Settings & Preferences</h2>
            <p className="text-xs text-muted">Persisted to database across sessions and devices</p>
          </div>
        </div>
        {statusMsg && <span className="text-xs text-emerald-400">{statusMsg}</span>}
      </div>

      <form onSubmit={saveAll} className="card-surface p-6 space-y-6">
        {/* Profile */}
        <div className="space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">User Profile</h3>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Full Name</label>
              <input type="text" value={fullName} onChange={(e) => setFullName(e.target.value)} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Username</label>
              <input type="text" value={username} onChange={(e) => setUsername(e.target.value)} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Email</label>
              <input type="text" disabled value={user.email} className="w-full px-3 py-2 rounded-xl surface-sub text-xs text-muted" />
            </div>
          </div>
        </div>

        {/* Schedule & Briefings */}
        <div className="space-y-3 pt-4 border-t border-theme">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">Morning Briefing, Evening Review & Hours</h3>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Morning Briefing</label>
              <input type="time" value={form.morning_briefing_time} onChange={(e) => setForm({ ...form, morning_briefing_time: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Evening Review</label>
              <input type="time" value={form.evening_review_time} onChange={(e) => setForm({ ...form, evening_review_time: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Timezone</label>
              <input type="text" value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">High Energy Period</label>
              <select value={form.high_energy_period} onChange={(e) => setForm({ ...form, high_energy_period: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs">
                <option value="morning">Morning</option>
                <option value="afternoon">Afternoon</option>
                <option value="evening">Evening</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Work Start</label>
              <input type="time" value={form.working_hours_start} onChange={(e) => setForm({ ...form, working_hours_start: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Work End</label>
              <input type="time" value={form.working_hours_end} onChange={(e) => setForm({ ...form, working_hours_end: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Study Start</label>
              <input type="time" value={form.study_hours_start} onChange={(e) => setForm({ ...form, study_hours_start: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Study End</label>
              <input type="time" value={form.study_hours_end} onChange={(e) => setForm({ ...form, study_hours_end: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
          </div>
        </div>

        {/* Morning & Evening Assistant Settings */}
        <div className="space-y-4 pt-4 border-t border-theme">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">
              Morning &amp; Evening Assistant Settings
            </h3>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={async () => {
                  await apiFetch("/briefings/test-notification?channel=morning_briefing", { method: "POST" });
                  setStatusMsg("Test Morning notification sent to Notification Center.");
                  onUpdated();
                }}
                className="px-3 py-1 rounded-lg btn-secondary text-xs"
              >
                Test Morning Alert
              </button>
              <button
                type="button"
                onClick={async () => {
                  await apiFetch("/briefings/test-notification?channel=evening_review", { method: "POST" });
                  setStatusMsg("Test Evening notification sent to Notification Center.");
                  onUpdated();
                }}
                className="px-3 py-1 rounded-lg btn-secondary text-xs"
              >
                Test Evening Alert
              </button>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {/* Morning Assistant */}
            <div className="p-4 rounded-xl surface-sub space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">Morning Assistant</span>
                <label className="flex items-center gap-1.5 text-xs">
                  <input
                    type="checkbox"
                    checked={form.morning_notification_enabled}
                    onChange={(e) => setForm({ ...form, morning_notification_enabled: e.target.checked })}
                  />
                  Enable
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-muted mb-1">Briefing Time</label>
                  <input
                    type="time"
                    value={form.morning_briefing_time}
                    onChange={(e) => setForm({ ...form, morning_briefing_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">First Reminder</label>
                  <input
                    type="time"
                    value={form.morning_first_reminder_time}
                    onChange={(e) => setForm({ ...form, morning_first_reminder_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Repeat Interval</label>
                  <select
                    value={[5, 10, 15, 30, 60].includes(form.morning_repeat_interval_minutes) ? String(form.morning_repeat_interval_minutes) : "custom"}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (v !== "custom") setForm({ ...form, morning_repeat_interval_minutes: Number(v) });
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  >
                    <option value="5">Every 5 min</option>
                    <option value="10">Every 10 min</option>
                    <option value="15">Every 15 min</option>
                    <option value="30">Every 30 min</option>
                    <option value="60">Every 1 hour</option>
                    <option value="custom">Custom ({form.morning_repeat_interval_minutes}m)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Custom Min</label>
                  <input
                    type="number"
                    min={1}
                    max={720}
                    value={form.morning_repeat_interval_minutes}
                    onChange={(e) => setForm({ ...form, morning_repeat_interval_minutes: Number(e.target.value) || 15 })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Max Attempts</label>
                  <input
                    type="number"
                    min={1}
                    max={50}
                    value={form.morning_max_attempts}
                    onChange={(e) => setForm({ ...form, morning_max_attempts: Number(e.target.value) || 1 })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">End Time</label>
                  <input
                    type="time"
                    value={form.morning_end_time}
                    onChange={(e) => setForm({ ...form, morning_end_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-wrap gap-3 text-[11px]">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={form.morning_repeat_enabled}
                    onChange={(e) => setForm({ ...form, morning_repeat_enabled: e.target.checked })}
                  />
                  Repeat if unacknowledged
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={form.morning_stop_on_ack}
                    onChange={(e) => setForm({ ...form, morning_stop_on_ack: e.target.checked })}
                  />
                  Stop on open/acknowledge
                </label>
              </div>
            </div>

            {/* Evening Assistant */}
            <div className="p-4 rounded-xl surface-sub space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">Evening Assistant</span>
                <label className="flex items-center gap-1.5 text-xs">
                  <input
                    type="checkbox"
                    checked={form.evening_notification_enabled}
                    onChange={(e) => setForm({ ...form, evening_notification_enabled: e.target.checked })}
                  />
                  Enable
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-muted mb-1">Review Time</label>
                  <input
                    type="time"
                    value={form.evening_review_time}
                    onChange={(e) => setForm({ ...form, evening_review_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">End Time</label>
                  <input
                    type="time"
                    value={form.evening_end_time}
                    onChange={(e) => setForm({ ...form, evening_end_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Repeat Interval</label>
                  <select
                    value={[5, 10, 15, 30, 60].includes(form.evening_repeat_interval_minutes) ? String(form.evening_repeat_interval_minutes) : "custom"}
                    onChange={(e) => {
                      const v = e.target.value;
                      if (v !== "custom") setForm({ ...form, evening_repeat_interval_minutes: Number(v) });
                    }}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  >
                    <option value="5">Every 5 min</option>
                    <option value="10">Every 10 min</option>
                    <option value="15">Every 15 min</option>
                    <option value="30">Every 30 min</option>
                    <option value="60">Every 1 hour</option>
                    <option value="custom">Custom ({form.evening_repeat_interval_minutes}m)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Custom Min</label>
                  <input
                    type="number"
                    min={1}
                    max={720}
                    value={form.evening_repeat_interval_minutes}
                    onChange={(e) => setForm({ ...form, evening_repeat_interval_minutes: Number(e.target.value) || 15 })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Max Attempts</label>
                  <input
                    type="number"
                    min={1}
                    max={50}
                    value={form.evening_max_attempts}
                    onChange={(e) => setForm({ ...form, evening_max_attempts: Number(e.target.value) || 1 })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
              </div>
              <div className="flex flex-wrap gap-3 text-[11px]">
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={form.evening_repeat_enabled}
                    onChange={(e) => setForm({ ...form, evening_repeat_enabled: e.target.checked })}
                  />
                  Repeat if incomplete
                </label>
                <label className="flex items-center gap-1.5">
                  <input
                    type="checkbox"
                    checked={form.evening_stop_on_complete}
                    onChange={(e) => setForm({ ...form, evening_stop_on_complete: e.target.checked })}
                  />
                  Stop after review saved
                </label>
              </div>
            </div>

            {/* Morning Daily Intention */}
            <div className="p-4 rounded-xl surface-sub space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-semibold">Morning Daily Intention</span>
                <label className="flex items-center gap-1.5 text-xs">
                  <input
                    type="checkbox"
                    checked={form.intention_enabled}
                    onChange={(e) => setForm({ ...form, intention_enabled: e.target.checked })}
                  />
                  Enable
                </label>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-muted mb-1">Asking Time</label>
                  <input
                    type="time"
                    value={form.intention_time}
                    onChange={(e) => setForm({ ...form, intention_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">End Time</label>
                  <input
                    type="time"
                    value={form.intention_end_time}
                    onChange={(e) => setForm({ ...form, intention_end_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Repeat (min)</label>
                  <input
                    type="number"
                    min={1}
                    max={720}
                    value={form.intention_repeat_interval_minutes}
                    onChange={(e) => setForm({ ...form, intention_repeat_interval_minutes: Number(e.target.value) || 15 })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Max Attempts</label>
                  <input
                    type="number"
                    min={1}
                    max={50}
                    value={form.intention_max_attempts}
                    onChange={(e) => setForm({ ...form, intention_max_attempts: Number(e.target.value) || 1 })}
                    className="w-full px-2.5 py-1.5 rounded-lg text-xs"
                  />
                </div>
              </div>
              <label className="flex items-center gap-1.5 text-[11px]">
                <input
                  type="checkbox"
                  checked={form.intention_repeat_enabled}
                  onChange={(e) => setForm({ ...form, intention_repeat_enabled: e.target.checked })}
                />
                Repeat until saved or skipped
              </label>
            </div>
          </div>
        </div>

        {/* Notifications & Quiet Hours */}
        <div className="space-y-3 pt-4 border-t border-theme">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">Notifications & Quiet Hours</h3>
            <button type="button" onClick={() => requestNotificationPermission()} className="px-3 py-1 rounded-lg btn-secondary text-xs flex items-center gap-1">
              <Bell className="w-3.5 h-3.5" /> Request Push Permission
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Default Interval (m)</label>
              <input type="number" min={1} value={form.default_reminder_interval_minutes} onChange={(e) => setForm({ ...form, default_reminder_interval_minutes: Number(e.target.value) })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Default Snooze (m)</label>
              <input type="number" min={1} value={form.default_snooze_minutes} onChange={(e) => setForm({ ...form, default_snooze_minutes: Number(e.target.value) })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Sound</label>
              <select value={form.notification_sound} onChange={(e) => setForm({ ...form, notification_sound: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs">
                <option value="chime">Chime</option>
                <option value="bell">Bell</option>
                <option value="soft">Soft</option>
              </select>
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={form.notifications_enabled} onChange={(e) => setForm({ ...form, notifications_enabled: e.target.checked })} />
                Notifications Enabled
              </label>
            </div>
            <div className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={form.quiet_hours_enabled} onChange={(e) => setForm({ ...form, quiet_hours_enabled: e.target.checked })} />
              Quiet Hours
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Quiet Start</label>
              <input type="time" value={form.quiet_hours_start} onChange={(e) => setForm({ ...form, quiet_hours_start: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Quiet End</label>
              <input type="time" value={form.quiet_hours_end} onChange={(e) => setForm({ ...form, quiet_hours_end: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Dismissed Retention (days)</label>
              <input type="number" min={1} max={365} value={form.notification_dismissed_retention_days ?? 7} onChange={(e) => setForm({ ...form, notification_dismissed_retention_days: Number(e.target.value) || 7 })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Read Retention (days)</label>
              <input type="number" min={1} max={365} value={form.notification_read_retention_days ?? 30} onChange={(e) => setForm({ ...form, notification_read_retention_days: Number(e.target.value) || 30 })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={form.notification_auto_cleanup_enabled ?? true} onChange={(e) => setForm({ ...form, notification_auto_cleanup_enabled: e.target.checked })} />
                Auto-Cleanup Logs
              </label>
            </div>
            <div className="flex items-end pb-1">
              <button
                type="button"
                onClick={async () => {
                  const res = await apiFetch<{ deleted_count: number }>("/notifications/cleanup", { method: "POST" });
                  setStatusMsg(`Cleaned ${res.deleted_count} expired notification log(s). Tasks & reminders untouched.`);
                }}
                className="px-3 py-2 rounded-xl btn-secondary text-xs"
              >
                Run Cleanup Now
              </button>
            </div>
          </div>
        </div>

        {/* Appearance & AI */}
        <div className="space-y-3 pt-4 border-t border-theme">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">Appearance & AI Personal Assistant</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Theme</label>
              <select value={form.theme} onChange={(e) => setForm({ ...form, theme: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs">
                <option value="dark">Dark</option>
                <option value="light">Light</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Language</label>
              <select value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs">
                <option value="en">English</option>
                <option value="es">Español</option>
                <option value="hi">हिन्दी</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">AI Provider (Server-side)</label>
              <select value={form.ai_provider} onChange={(e) => setForm({ ...form, ai_provider: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs">
                <option value="local_heuristic">Built-in Offline Engine</option>
                <option value="openai">OpenAI</option>
                <option value="gemini">Google Gemini</option>
                <option value="openai_compatible">OpenAI Compatible</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">AI Model</label>
              <input type="text" value={form.ai_model} onChange={(e) => setForm({ ...form, ai_model: e.target.value })} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
            </div>
          </div>
          <div className="flex flex-wrap gap-4 pt-1 text-xs">
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={form.ai_enabled ?? true} onChange={(e) => setForm({ ...form, ai_enabled: e.target.checked })} />
              Enable AI Personal Assistant
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={form.ai_personalization_enabled ?? true} onChange={(e) => setForm({ ...form, ai_personalization_enabled: e.target.checked })} />
              AI Personalization
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={form.ai_require_confirmation ?? true} onChange={(e) => setForm({ ...form, ai_require_confirmation: e.target.checked })} />
              Require Confirmation Before AI Actions
            </label>
          </div>
        </div>

        <button type="submit" className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-2">
          <Save className="w-4 h-4" /> Save All Settings
        </button>
      </form>

      {/* Backup & Security */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="card-surface p-5 space-y-3">
          <h3 className="text-sm font-semibold">Data Backup & Restore</h3>
          <div className="flex flex-wrap gap-2">
            <button onClick={exportBackup} className="px-4 py-2 rounded-xl btn-secondary text-xs flex items-center gap-1.5">
              <Download className="w-4 h-4" /> Export Full JSON Backup
            </button>
            <label className="px-4 py-2 rounded-xl btn-secondary text-xs flex items-center gap-1.5 cursor-pointer">
              <Upload className="w-4 h-4" /> Restore Backup
              <input
                type="file"
                accept=".json"
                className="hidden"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) importBackup(f);
                }}
              />
            </label>
            {onOpenRecycleBin && (
              <button
                type="button"
                onClick={onOpenRecycleBin}
                className="px-4 py-2 rounded-xl border border-rose-500/35 bg-rose-500/10 text-rose-500 text-xs flex items-center gap-1.5"
              >
                <Trash2 className="w-4 h-4" /> Open Recycle Bin
              </button>
            )}
          </div>
        </div>

        <form onSubmit={changePassword} className="card-surface p-5 space-y-2.5">
          <h3 className="text-sm font-semibold flex items-center gap-1.5">
            <Shield className="w-4 h-4 text-emerald-400" /> Account Security
          </h3>
          <input type="password" required value={currentPassword} onChange={(e) => setCurrentPassword(e.target.value)} placeholder="Current password" className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
          <input type="password" required minLength={6} value={newPassword} onChange={(e) => setNewPassword(e.target.value)} placeholder="New password" className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
          <button type="submit" className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-medium">
            Update Password
          </button>
        </form>
      </div>
    </div>
  );
}
