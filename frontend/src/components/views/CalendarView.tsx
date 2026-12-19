"use client";

import React, { useEffect, useState } from "react";
import { Calendar as CalendarIcon, Plus, AlertTriangle, Clock } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DeleteButton, PendingDeleteTarget } from "@/components/DeleteSystem";
import type { CalendarEvent } from "@/lib/types";

interface CalendarViewProps {
  onRequestDelete?: (target: PendingDeleteTarget) => void;
}

export function CalendarView({ onRequestDelete }: CalendarViewProps) {
  const [mode, setMode] = useState<"daily" | "weekly" | "monthly" | "agenda">("daily");
  const [selectedDate, setSelectedDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [events, setEvents] = useState<CalendarEvent[]>([]);
  const [studySessions, setStudySessions] = useState<Array<{ id: string; title: string; date: string; start_time: string; minutes: number; is_completed: boolean }>>([]);
  const [taskDeadlines, setTaskDeadlines] = useState<Array<{ id: string; title: string; due_date: string; status: string; category: string }>>([]);
  const [reminders, setReminders] = useState<Array<{ id: string; title: string; date: string; time: string }>>([]);

  const [title, setTitle] = useState("");
  const [category, setCategory] = useState("study");
  const [startTime, setStartTime] = useState("10:00");
  const [endTime, setEndTime] = useState("11:00");
  const [conflictAlert, setConflictAlert] = useState<{ conflicts: Array<{ title: string }>; suggested_slots: Array<{ start_at: string; end_at: string }> } | null>(null);
  const [dragEventId, setDragEventId] = useState<string | null>(null);

  const loadCalendar = async () => {
    const res = await apiFetch<{
      events: CalendarEvent[];
      study_sessions: typeof studySessions;
      task_deadlines: typeof taskDeadlines;
      reminders: typeof reminders;
    }>("/calendar/events");
    setEvents(res.events);
    setStudySessions(res.study_sessions);
    setTaskDeadlines(res.task_deadlines);
    setReminders(res.reminders);
  };

  useEffect(() => {
    if (typeof window !== "undefined" && window.innerWidth < 768) {
      setMode("agenda");
    }
    loadCalendar().catch(() => undefined);
  }, []);

  const catColor: Record<string, string> = {
    study: "#6366f1",
    personal: "#10b981",
    reminder: "#f59e0b",
    deadline: "#ef4444",
    habit: "#06b6d4",
    completed: "#64748b",
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    const res = await apiFetch<{
      event: CalendarEvent;
      conflict_check: { has_conflicts: boolean; conflicts: Array<{ title: string }>; suggested_slots: Array<{ start_at: string; end_at: string }> };
    }>("/calendar/events", {
      method: "POST",
      body: JSON.stringify({
        title: title.trim(),
        category,
        color: catColor[category] || "#6366f1",
        start_at: `${selectedDate}T${startTime}:00Z`,
        end_at: `${selectedDate}T${endTime}:00Z`,
      }),
    });
    if (res.conflict_check.has_conflicts) {
      setConflictAlert(res.conflict_check);
    } else {
      setConflictAlert(null);
    }
    setTitle("");
    await loadCalendar();
  };

  const moveEventToHour = async (eventId: string, hour: number) => {
    const ev = events.find((x) => x.id === eventId);
    if (!ev) return;
    const durMs = new Date(ev.end_at).getTime() - new Date(ev.start_at).getTime();
    const newStart = new Date(`${selectedDate}T${String(hour).padStart(2, "0")}:00:00Z`);
    const newEnd = new Date(newStart.getTime() + Math.max(1800000, durMs));
    const res = await apiFetch<{
      conflict_check: { has_conflicts: boolean; conflicts: Array<{ title: string }>; suggested_slots: Array<{ start_at: string; end_at: string }> };
    }>(`/calendar/events/${ev.id}`, {
      method: "PATCH",
      body: JSON.stringify({ start_at: newStart.toISOString(), end_at: newEnd.toISOString() }),
    });
    setConflictAlert(res.conflict_check.has_conflicts ? res.conflict_check : null);
    await loadCalendar();
  };

  const hours = Array.from({ length: 17 }, (_, i) => i + 6); // 06:00 .. 22:00
  const dayEvents = events.filter((e) => e.start_at.slice(0, 10) === selectedDate);
  const dayStudy = studySessions.filter((s) => s.date === selectedDate);
  const dayReminders = reminders.filter((r) => r.date === selectedDate);

  // Build week days around selectedDate
  const base = new Date(`${selectedDate}T00:00:00Z`);
  const weekDates = Array.from({ length: 7 }, (_, i) => {
    const d = new Date(base);
    d.setUTCDate(base.getUTCDate() - ((base.getUTCDay() + 6) % 7) + i);
    return d.toISOString().slice(0, 10);
  });

  // Month grid
  const monthStart = new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth(), 1));
  const daysInMonth = new Date(Date.UTC(base.getUTCFullYear(), base.getUTCMonth() + 1, 0)).getUTCDate();
  const monthDays = Array.from({ length: daysInMonth }, (_, i) => {
    const d = new Date(monthStart);
    d.setUTCDate(i + 1);
    return d.toISOString().slice(0, 10);
  });

  return (
    <div className="space-y-5">
      <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <CalendarIcon className="w-5 h-5 text-indigo-400" />
          <h2 className="font-semibold text-base">Calendar & Visual Timeline</h2>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <input
            type="date"
            value={selectedDate}
            onChange={(e) => setSelectedDate(e.target.value)}
            className="px-2.5 py-1.5 rounded-lg text-xs"
          />
          {(["daily", "weekly", "monthly", "agenda"] as const).map((m) => (
            <button
              key={m}
              onClick={() => setMode(m)}
              className={`px-3 py-1.5 rounded-lg text-xs capitalize ${
                mode === m ? "bg-indigo-600 text-white" : "btn-secondary"
              }`}
            >
              {m}
            </button>
          ))}
        </div>
      </div>

      {/* Create Event with Conflict Detection */}
      <form onSubmit={handleCreate} className="card-surface p-4 flex flex-wrap gap-2 items-end">
        <div className="flex-1 min-w-[180px]">
          <label className="block text-[11px] text-muted mb-1">Event Title</label>
          <input type="text" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Schedule block..." className="w-full px-3 py-2 rounded-xl text-xs" />
        </div>
        <div>
          <label className="block text-[11px] text-muted mb-1">Category</label>
          <select value={category} onChange={(e) => setCategory(e.target.value)} className="px-2.5 py-2 rounded-xl text-xs">
            <option value="study">Study</option>
            <option value="personal">Personal</option>
            <option value="reminder">Reminder</option>
            <option value="deadline">Deadline</option>
            <option value="habit">Habit</option>
          </select>
        </div>
        <div>
          <label className="block text-[11px] text-muted mb-1">Start</label>
          <input type="time" value={startTime} onChange={(e) => setStartTime(e.target.value)} className="px-2.5 py-2 rounded-xl text-xs" />
        </div>
        <div>
          <label className="block text-[11px] text-muted mb-1">End</label>
          <input type="time" value={endTime} onChange={(e) => setEndTime(e.target.value)} className="px-2.5 py-2 rounded-xl text-xs" />
        </div>
        <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1">
          <Plus className="w-4 h-4" /> Add Block
        </button>
      </form>

      {conflictAlert && (
        <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-500/40 space-y-2 text-xs">
          <p className="font-semibold text-amber-500 flex items-center gap-1.5">
            <AlertTriangle className="w-4 h-4" /> Scheduling Conflict Detected with:{" "}
            {conflictAlert.conflicts.map((c) => c.title).join(", ")}
          </p>
          {conflictAlert.suggested_slots.length > 0 && (
            <p className="text-muted">
              Suggested available slots:{" "}
              {conflictAlert.suggested_slots
                .map((s) => `${s.start_at.slice(11, 16)}–${s.end_at.slice(11, 16)}`)
                .join(" | ")}
            </p>
          )}
        </div>
      )}

      {mode === "daily" && (
        <div className="card-surface p-4 space-y-1">
          <p className="text-xs text-muted mb-3">Hourly Timeline ({selectedDate}) – Drag events to another hour slot to reschedule</p>
          {hours.map((hr) => {
            const hh = `${String(hr).padStart(2, "0")}:00`;
            const slotEvents = dayEvents.filter((e) => new Date(e.start_at).getUTCHours() === hr);
            const slotStudy = dayStudy.filter((s) => Number((s.start_time || "08:00").split(":")[0]) === hr);
            const slotRem = dayReminders.filter((r) => Number((r.time || "09:00").split(":")[0]) === hr);
            return (
              <div
                key={hr}
                onDragOver={(e) => e.preventDefault()}
                onDrop={() => {
                  if (dragEventId) moveEventToHour(dragEventId, hr);
                  setDragEventId(null);
                }}
                className="flex gap-3 py-2 border-t border-theme min-h-[46px]"
              >
                <span className="w-14 text-xs font-mono text-muted shrink-0">{hh}</span>
                <div className="flex-1 flex flex-wrap gap-2">
                  {slotEvents.map((ev) => (
                    <div
                      key={ev.id}
                      draggable
                      onDragStart={() => setDragEventId(ev.id)}
                      style={{ borderLeftColor: ev.color }}
                      className="px-3 py-1.5 rounded-lg surface-sub border-l-4 text-xs cursor-grab inline-flex items-center gap-2"
                    >
                      <span><strong>{ev.title}</strong> ({ev.category})</span>
                      {onRequestDelete && (
                        <DeleteButton
                          compact
                          title={`Delete calendar event "${ev.title}"`}
                          onClick={() =>
                            onRequestDelete({ id: ev.id, item_type: "calendar_event", name: ev.title })
                          }
                        />
                      )}
                    </div>
                  ))}
                  {slotStudy.map((s) => (
                    <div key={s.id} className="px-3 py-1.5 rounded-lg bg-indigo-500/15 border border-indigo-500/40 text-xs">
                      [Study] {s.title} ({s.minutes}m)
                    </div>
                  ))}
                  {slotRem.map((r) => (
                    <div key={r.id} className="px-3 py-1.5 rounded-lg bg-amber-500/15 border border-amber-500/40 text-xs flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {r.title}
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {mode === "weekly" && (
        <div className="grid grid-cols-1 md:grid-cols-7 gap-2">
          {weekDates.map((d) => {
            const items = [
              ...events.filter((e) => e.start_at.slice(0, 10) === d).map((e) => ({ id: e.id, label: e.title, kind: e.category })),
              ...studySessions.filter((s) => s.date === d).map((s) => ({ id: s.id, label: s.title, kind: "study" })),
            ];
            return (
              <div key={d} onClick={() => setSelectedDate(d)} className={`card-surface p-3 cursor-pointer ${d === selectedDate ? "border-indigo-500" : ""}`}>
                <p className="text-xs font-semibold mb-2">{d}</p>
                <div className="space-y-1">
                  {items.map((it) => (
                    <div key={it.id} className="p-1.5 rounded surface-sub text-[11px] truncate">
                      {it.label}
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {mode === "monthly" && (
        <div className="overflow-x-auto -mx-1 px-1">
          <div className="grid grid-cols-7 gap-1.5 sm:gap-2 min-w-[520px]">
            {monthDays.map((d) => {
              const count =
                events.filter((e) => e.start_at.slice(0, 10) === d).length +
                studySessions.filter((s) => s.date === d).length;
              return (
                <div
                  key={d}
                  onClick={() => {
                    setSelectedDate(d);
                    setMode("daily");
                  }}
                  className={`card-surface p-2 sm:p-2.5 cursor-pointer min-h-[60px] sm:min-h-[68px] ${d === selectedDate ? "border-indigo-500" : ""}`}
                >
                  <span className="text-xs font-medium">{d.slice(8)}</span>
                  {count > 0 && <p className="text-[10px] text-indigo-500 mt-1">{count} item(s)</p>}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {mode === "agenda" && (
        <div className="card-surface p-4 space-y-2">
          {events.map((e) => (
            <div key={e.id} className="p-3 rounded-xl surface-sub flex flex-wrap items-center justify-between gap-2 text-xs">
              <span><strong>{e.title}</strong> ({e.category})</span>
              <div className="flex items-center gap-2">
                <span className="font-mono text-muted">{e.start_at.slice(0, 16).replace("T", " ")}</span>
                {onRequestDelete && (
                  <DeleteButton
                    compact
                    title={`Delete calendar event "${e.title}"`}
                    onClick={() => onRequestDelete({ id: e.id, item_type: "calendar_event", name: e.title })}
                  />
                )}
              </div>
            </div>
          ))}
          {taskDeadlines.map((t) => (
            <div key={t.id} className="p-3 rounded-xl surface-sub flex justify-between text-xs">
              <span>[Task Deadline] {t.title}</span>
              <span className="font-mono text-muted">{t.due_date?.slice(0, 10)}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
