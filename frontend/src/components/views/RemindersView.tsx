"use client";

import React, { useState } from "react";
import { Bell, Plus, Check, Clock, RotateCcw, Trash2, Eye, Power } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { BulkActionBar, DeleteButton, PendingDeleteTarget } from "@/components/DeleteSystem";
import type { Reminder } from "@/lib/types";

interface RemindersViewProps {
  reminders: Reminder[];
  onRefresh: () => void;
  onRequestDelete: (target: PendingDeleteTarget) => void;
}

const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function RemindersView({ reminders, onRefresh, onRequestDelete }: RemindersViewProps) {
  const [selectedRems, setSelectedRems] = useState<Record<string, boolean>>({});
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [reminderDate, setReminderDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [exactTime, setExactTime] = useState("09:00");
  const [startTime, setStartTime] = useState("09:00");
  const [endTime, setEndTime] = useState("12:00");
  const [useWindow, setUseWindow] = useState(false);
  const [repeatType, setRepeatType] = useState("none");
  const [repeatVal, setRepeatVal] = useState(30);
  const [weekdays, setWeekdays] = useState<number[]>([0, 1, 2, 3, 4]);
  const [sound, setSound] = useState("chime");
  const [priority, setPriority] = useState("medium");
  const [snoozeMins, setSnoozeMins] = useState(10);
  const [previewSlots, setPreviewSlots] = useState<string[] | null>(null);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    await apiFetch("/reminders", {
      method: "POST",
      body: JSON.stringify({
        title: title.trim(),
        description,
        reminder_date: reminderDate,
        exact_time: exactTime,
        start_time: useWindow ? startTime : null,
        end_time: useWindow ? endTime : null,
        repeat_interval_type: repeatType,
        repeat_interval_value: repeatType === "none" ? 0 : repeatVal,
        repeat_weekdays: repeatType === "weekdays" ? weekdays : [],
        notification_sound: sound,
        priority,
        snooze_duration_minutes: snoozeMins,
        auto_repeat: repeatType !== "none",
      }),
    });
    setTitle("");
    setDescription("");
    onRefresh();
  };

  const applyPreset = (mins: number) => {
    setRepeatType("minutes");
    setRepeatVal(mins);
  };

  const handleAction = async (id: string, action: string) => {
    await apiFetch(`/reminders/${id}/action`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    onRefresh();
  };

  const toggleActive = async (r: Reminder) => {
    await apiFetch(`/reminders/${r.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_active: !r.is_active }),
    });
    onRefresh();
  };

  const openPreview = async (id: string) => {
    const res = await apiFetch<{ occurrences: string[] }>(`/reminders/${id}/preview`);
    setPreviewSlots(res.occurrences);
  };

  return (
    <div className="space-y-6">
      <div className="card-surface p-6">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-amber-400" />
            <h2 className="font-semibold text-base">Smart Reminder Engine</h2>
          </div>
          <button
            onClick={async () => {
              await apiFetch("/reminders/process-due", { method: "POST" });
              onRefresh();
            }}
            className="px-3 py-1.5 rounded-lg btn-secondary  text-xs"
          >
            Check & Dispatch Due Now
          </button>
        </div>

        <form onSubmit={handleCreate} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Reminder title (e.g. Complete JavaScript assignment)"
              className="px-3 py-2.5 rounded-xl surface-sub text-sm"
            />
            <input
              type="text"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="Description / instructions..."
              className="px-3 py-2.5 rounded-xl surface-sub text-sm"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Date</label>
              <input
                type="date"
                value={reminderDate}
                onChange={(e) => setReminderDate(e.target.value)}
                className="w-full px-3 py-2 rounded-xl surface-sub text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Exact Time</label>
              <input
                type="time"
                value={exactTime}
                onChange={(e) => setExactTime(e.target.value)}
                className="w-full px-3 py-2 rounded-xl surface-sub text-xs"
              />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Repeat Schedule</label>
              <select
                value={repeatType}
                onChange={(e) => setRepeatType(e.target.value)}
                className="w-full px-3 py-2 rounded-xl surface-sub text-xs"
              >
                <option value="none">No Repeat</option>
                <option value="minutes">Every N Minutes</option>
                <option value="hours">Every N Hours</option>
                <option value="daily">Daily</option>
                <option value="weekly">Weekly</option>
                <option value="monthly">Monthly</option>
                <option value="weekdays">Selected Weekdays</option>
                <option value="custom">Custom Minutes</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Interval Value</label>
              <input
                type="number"
                min={1}
                disabled={repeatType === "none"}
                value={repeatVal}
                onChange={(e) => setRepeatVal(Number(e.target.value))}
                className="w-full px-3 py-2 rounded-xl surface-sub text-xs disabled:opacity-40"
              />
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] text-muted mr-1">Quick Intervals:</span>
            {[1, 5, 10, 15, 30].map((m) => (
              <button
                key={m}
                type="button"
                onClick={() => applyPreset(m)}
                className="px-2.5 py-1 rounded-lg btn-secondary hover:bg-indigo-600 text-[11px]"
              >
                {m}m
              </button>
            ))}
            <button
              type="button"
              onClick={() => {
                setRepeatType("hours");
                setRepeatVal(1);
              }}
              className="px-2.5 py-1 rounded-lg btn-secondary hover:bg-indigo-600 text-[11px]"
            >
              1h
            </button>
            <button
              type="button"
              onClick={() => {
                setRepeatType("hours");
                setRepeatVal(2);
              }}
              className="px-2.5 py-1 rounded-lg btn-secondary hover:bg-indigo-600 text-[11px]"
            >
              2h
            </button>
          </div>

          {repeatType === "weekdays" && (
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((day, idx) => (
                <button
                  key={day}
                  type="button"
                  onClick={() =>
                    setWeekdays((prev) => (prev.includes(idx) ? prev.filter((x) => x !== idx) : [...prev, idx]))
                  }
                  className={`px-3 py-1 rounded-lg text-xs ${
                    weekdays.includes(idx) ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
                  }`}
                >
                  {day}
                </button>
              ))}
            </div>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
            <label className="flex items-center gap-2 text-xs text-muted">
              <input type="checkbox" checked={useWindow} onChange={(e) => setUseWindow(e.target.checked)} />
              Enforce Start–End Window
            </label>
            {useWindow && (
              <>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Start Window</label>
                  <input
                    type="time"
                    value={startTime}
                    onChange={(e) => setStartTime(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl surface-sub text-xs"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-muted mb-1">Stop at End Time</label>
                  <input
                    type="time"
                    value={endTime}
                    onChange={(e) => setEndTime(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl surface-sub text-xs"
                  />
                </div>
              </>
            )}
            <div className="grid grid-cols-3 gap-2 sm:col-span-4 lg:col-span-2">
              <div>
                <label className="block text-[11px] text-muted mb-1">Sound</label>
                <select
                  value={sound}
                  onChange={(e) => setSound(e.target.value)}
                  className="w-full px-2 py-2 rounded-xl surface-sub text-xs"
                >
                  <option value="chime">Chime</option>
                  <option value="bell">Bell</option>
                  <option value="soft">Soft</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Priority</label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="w-full px-2 py-2 rounded-xl surface-sub text-xs"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Snooze (m)</label>
                <input
                  type="number"
                  min={1}
                  value={snoozeMins}
                  onChange={(e) => setSnoozeMins(Number(e.target.value))}
                  className="w-full px-2 py-2 rounded-xl surface-sub text-xs"
                />
              </div>
            </div>
          </div>

          <button type="submit" className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5">
            <Plus className="w-4 h-4" /> Schedule Reminder
          </button>
        </form>
      </div>

      {/* Reminders List */}
      <div className="space-y-3">
        <BulkActionBar
          totalCount={reminders.length}
          selectedCount={Object.values(selectedRems).filter(Boolean).length}
          onSelectAll={() => {
            const next: Record<string, boolean> = {};
            reminders.forEach((r) => (next[r.id] = true));
            setSelectedRems(next);
          }}
          onDeselectAll={() => setSelectedRems({})}
          onDeleteSelected={() => {
            const bulk = reminders
              .filter((r) => selectedRems[r.id])
              .map((r) => ({ id: r.id, item_type: "reminder", name: r.title }));
            onRequestDelete({
              id: "bulk-reminders",
              item_type: "reminder",
              name: `${bulk.length} reminders`,
              bulkItems: bulk,
            });
            setSelectedRems({});
          }}
        />
        {reminders.map((r) => (
          <div key={r.id} className="card-surface p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div className="flex items-start gap-2.5 min-w-0 flex-1">
              <input
                type="checkbox"
                title="Select for bulk delete"
                checked={!!selectedRems[r.id]}
                onChange={(e) => setSelectedRems({ ...selectedRems, [r.id]: e.target.checked })}
                className="mt-1 accent-rose-500 cursor-pointer"
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 flex-wrap">
                  <h3 className={`text-sm font-semibold ${r.is_completed ? "line-through text-muted" : ""}`}>{r.title}</h3>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] ${r.is_active ? "bg-emerald-500/15 text-emerald-500" : "btn-secondary text-muted"}`}>
                    {r.is_completed ? "Completed" : r.is_active ? "Active" : "Paused"}
                  </span>
                </div>
                <p className="text-xs text-muted mt-1">
                  {r.reminder_date} at {r.exact_time}
                  {r.start_time && r.end_time ? ` (${r.start_time}–${r.end_time})` : ""} •{" "}
                  {r.repeat_interval_type === "none"
                    ? "One-time"
                    : `Every ${r.repeat_interval_value || 1} ${r.repeat_interval_type}`}{" "}
                  • Sound: {r.notification_sound} • Snooze: {r.snooze_duration_minutes}m
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 shrink-0">
              <button onClick={() => openPreview(r.id)} className="px-2.5 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1">
                <Eye className="w-3.5 h-3.5" /> Preview
              </button>
              <button onClick={() => toggleActive(r)} className="px-2.5 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1">
                <Power className="w-3.5 h-3.5" /> {r.is_active ? "Pause" : "Enable"}
              </button>
              {!r.is_completed && (
                <>
                  <button onClick={() => handleAction(r.id, "complete")} className="px-2.5 py-1.5 rounded-lg bg-emerald-500/15 text-emerald-500 text-xs flex items-center gap-1">
                    <Check className="w-3.5 h-3.5" /> Complete
                  </button>
                  <button onClick={() => handleAction(r.id, "snooze")} className="px-2.5 py-1.5 rounded-lg bg-amber-500/15 text-amber-500 text-xs flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" /> Snooze
                  </button>
                  <button onClick={() => handleAction(r.id, "remind_again")} className="px-2.5 py-1.5 rounded-lg bg-cyan-500/15 text-cyan-500 text-xs flex items-center gap-1">
                    <RotateCcw className="w-3.5 h-3.5" /> Again
                  </button>
                </>
              )}
              <DeleteButton
                compact
                title={`Delete reminder "${r.title}"`}
                onClick={() => onRequestDelete({ id: r.id, item_type: "reminder", name: r.title })}
              />
            </div>
          </div>
        ))}
      </div>

      {previewSlots && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="card-surface p-6 w-full max-w-md space-y-3">
            <h3 className="font-semibold text-sm">Upcoming Scheduled Triggers</h3>
            <div className="max-h-64 overflow-y-auto space-y-1.5">
              {previewSlots.map((iso, i) => (
                <div key={i} className="px-3 py-1.5 rounded-lg surface-sub text-xs font-mono">
                  {i + 1}. {new Date(iso).toLocaleString()}
                </div>
              ))}
            </div>
            <button onClick={() => setPreviewSlots(null)} className="w-full py-2 rounded-xl bg-indigo-600 text-white text-xs">
              Close
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
