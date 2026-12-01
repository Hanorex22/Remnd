"use client";

import React, { useState } from "react";
import { X, Mic, Sparkles, CheckSquare, Bell, BookOpen, FileText, Flame } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface QuickAddModalProps {
  open: boolean;
  onClose: () => void;
  onCreated: () => void;
}

type Kind = "task" | "reminder" | "study" | "note" | "habit";

export function QuickAddModal({ open, onClose, onCreated }: QuickAddModalProps) {
  const [kind, setKind] = useState<Kind>("task");
  const [title, setTitle] = useState("");
  const [details, setDetails] = useState("");
  const [date, setDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [time, setTime] = useState("09:00");
  const [priority, setPriority] = useState("medium");
  const [repeatType, setRepeatType] = useState("none");
  const [repeatVal, setRepeatVal] = useState(30);
  const [listening, setListening] = useState(false);
  const [saving, setSaving] = useState(false);
  const [nlHint, setNlHint] = useState("");

  if (!open) return null;

  const startVoiceInput = () => {
    const SR =
      (window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown })
        .SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => unknown }).webkitSpeechRecognition;
    if (!SR) {
      setNlHint("Speech recognition is not supported in this browser; type natural language like 'remind me tomorrow at 7'.");
      return;
    }
    const rec = new SR() as {
      lang: string;
      onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
      onerror: () => void;
      onend: () => void;
      start: () => void;
    };
    rec.lang = "en-US";
    setListening(true);
    rec.onresult = (event) => {
      const transcript = event.results[0]?.[0]?.transcript || "";
      setTitle(transcript);
      applyNaturalLanguage(transcript);
    };
    rec.onerror = () => setListening(false);
    rec.onend = () => setListening(false);
    rec.start();
  };

  const applyNaturalLanguage = async (text: string) => {
    if (!text.trim()) return;
    try {
      const parsed = await apiFetch<{
        title: string;
        date: string;
        time: string;
        has_explicit_time: boolean;
        repeat_interval_type: string;
        repeat_interval_value: number;
        priority: string;
      }>(`/assistant/parse-nl?text=${encodeURIComponent(text)}`, { method: "POST" });
      if (parsed.has_explicit_time || parsed.repeat_interval_type !== "none") {
        setKind("reminder");
        setTitle(parsed.title);
        setDate(parsed.date);
        setTime(parsed.time);
        setPriority(parsed.priority);
        setRepeatType(parsed.repeat_interval_type);
        setRepeatVal(parsed.repeat_interval_value || 30);
        setNlHint(`Parsed: "${parsed.title}" on ${parsed.date} at ${parsed.time}`);
      }
    } catch {
      // Optional enhancement
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    setSaving(true);
    try {
      if (kind === "task") {
        await apiFetch("/tasks", {
          method: "POST",
          body: JSON.stringify({
            title: title.trim(),
            description: details,
            priority,
            due_date: `${date}T${time}:00Z`,
          }),
        });
      } else if (kind === "reminder") {
        await apiFetch("/reminders", {
          method: "POST",
          body: JSON.stringify({
            title: title.trim(),
            description: details,
            reminder_date: date,
            exact_time: time,
            repeat_interval_type: repeatType,
            repeat_interval_value: repeatVal,
            priority,
          }),
        });
      } else if (kind === "study") {
        await apiFetch("/study/plans", {
          method: "POST",
          body: JSON.stringify({
            title: title.trim(),
            raw_content: details || `- ${title.trim()}`,
            start_date: date,
            available_hours_per_day: 2,
          }),
        });
      } else if (kind === "note") {
        await apiFetch("/notes", {
          method: "POST",
          body: JSON.stringify({ title: title.trim(), content: details }),
        });
      } else if (kind === "habit") {
        await apiFetch("/habits", {
          method: "POST",
          body: JSON.stringify({ title: title.trim(), description: details, reminder_time: time }),
        });
      }
      setTitle("");
      setDetails("");
      setNlHint("");
      onCreated();
      onClose();
    } finally {
      setSaving(false);
    }
  };

  const tabs: { id: Kind; label: string; icon: React.ReactNode }[] = [
    { id: "task", label: "Task", icon: <CheckSquare className="w-3.5 h-3.5" /> },
    { id: "reminder", label: "Reminder", icon: <Bell className="w-3.5 h-3.5" /> },
    { id: "study", label: "Study", icon: <BookOpen className="w-3.5 h-3.5" /> },
    { id: "note", label: "Note", icon: <FileText className="w-3.5 h-3.5" /> },
    { id: "habit", label: "Habit", icon: <Flame className="w-3.5 h-3.5" /> },
  ];

  return (
    <div className="fixed inset-0 z-50 bg-black/65 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-lg card-surface p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-indigo-400" />
            <h2 className="font-semibold text-base">Quick Capture & Add</h2>
          </div>
          <button onClick={onClose} className="p-1.5 rounded-lg btn-secondary border-0">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5 mb-4">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setKind(t.id)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 transition ${
                kind === t.id ? "bg-indigo-600 text-white" : "btn-secondary"
              }`}
            >
              {t.icon}
              {t.label}
            </button>
          ))}
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div className="flex gap-2">
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              onBlur={() => applyNaturalLanguage(title)}
              placeholder='Try "Remind me tomorrow at 7 PM to study Python"'
              className="flex-1 px-3 py-2.5 rounded-xl text-sm"
            />
            <button
              type="button"
              onClick={startVoiceInput}
              title="Voice Input"
              className={`px-3 rounded-xl border transition ${
                listening
                  ? "bg-rose-600 border-rose-500 text-white animate-pulse"
                  : "btn-secondary"
              }`}
            >
              <Mic className="w-4 h-4" />
            </button>
          </div>

          {nlHint && <p className="text-xs text-cyan-500">{nlHint}</p>}

          <textarea
            rows={3}
            value={details}
            onChange={(e) => setDetails(e.target.value)}
            placeholder={kind === "study" ? "Paste topics or syllabus lines..." : "Description or notes..."}
            className="w-full px-3 py-2 rounded-xl text-sm"
          />

          {(kind === "task" || kind === "reminder" || kind === "study" || kind === "habit") && (
            <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
              <div>
                <label className="block text-[11px] text-muted mb-1">Date</label>
                <input
                  type="date"
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Time</label>
                <input
                  type="time"
                  value={time}
                  onChange={(e) => setTime(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Priority</label>
                <select
                  value={priority}
                  onChange={(e) => setPriority(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg text-xs"
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                  <option value="urgent">Urgent</option>
                </select>
              </div>
            </div>
          )}

          {kind === "reminder" && (
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] text-muted mb-1">Repeat Interval</label>
                <select
                  value={repeatType}
                  onChange={(e) => setRepeatType(e.target.value)}
                  className="w-full px-2.5 py-2 rounded-lg text-xs"
                >
                  <option value="none">One-time</option>
                  <option value="minutes">Every N minutes</option>
                  <option value="hours">Every N hours</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>
              {(repeatType === "minutes" || repeatType === "hours") && (
                <div>
                  <label className="block text-[11px] text-muted mb-1">Every</label>
                  <input
                    type="number"
                    min={1}
                    value={repeatVal}
                    onChange={(e) => setRepeatVal(Number(e.target.value))}
                    className="w-full px-2.5 py-2 rounded-lg text-xs"
                  />
                </div>
              )}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-xl btn-secondary text-xs font-medium">
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
            >
              {saving ? "Saving..." : `Save ${kind}`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
