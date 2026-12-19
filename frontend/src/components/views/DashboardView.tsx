"use client";

import React, { useEffect, useState } from "react";
import { Plus, Bell, BookOpen, CheckCircle2, Clock, Sparkles, ArrowRight, Flame } from "lucide-react";
import { apiFetch } from "@/lib/api";
import type { Reminder, StudyPlan, Task, User } from "@/lib/types";

interface DashboardViewProps {
  user: User;
  tasks: Task[];
  reminders: Reminder[];
  studyPlans: StudyPlan[];
  onQuickAdd: () => void;
  onNavigate: (view: string) => void;
  onRefresh: () => void;
}

export function DashboardView({
  user,
  tasks,
  reminders,
  studyPlans,
  onQuickAdd,
  onNavigate,
  onRefresh,
}: DashboardViewProps) {
  const [analytics, setAnalytics] = useState<{
    productivity_score: number;
    daily_motivation: string;
    tasks: { total: number; completed: number; completion_rate: number };
    study: { total_topics: number; completed_topics: number; completion_rate: number };
    focus: { sessions: number; total_minutes: number };
  } | null>(null);
  const [briefing, setBriefing] = useState<{
    greeting: string;
    date_label: string;
    total_planned: number;
    timeline: Array<{ id: string; kind: string; title: string; time: string; priority: string }>;
  } | null>(null);
  const [nowStr, setNowStr] = useState("");
  const [todayIntention, setTodayIntention] = useState<{ raw_text: string; status: string; completion_percentage: number } | null>(null);

  useEffect(() => {
    setNowStr(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
    const id = setInterval(() => {
      setNowStr(new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }));
    }, 30000);
    return () => clearInterval(id);
  }, []);

  useEffect(() => {
    apiFetch<typeof analytics>("/reports/analytics").then(setAnalytics).catch(() => undefined);
    apiFetch<typeof briefing>("/briefings/morning").then(setBriefing).catch(() => undefined);
    apiFetch<{ intention: typeof todayIntention }>("/intentions/today")
      .then((res) => setTodayIntention(res.intention))
      .catch(() => undefined);
  }, [tasks.length, reminders.length]);

  const hour = new Date().getHours();
  const timeGreeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
  const pendingPriorities = tasks
    .filter((t) => t.status !== "completed" && t.status !== "cancelled")
    .slice(0, 5);
  const upcomingReminders = reminders.filter((r) => r.is_active && !r.is_completed).slice(0, 5);

  const toggleTaskDone = async (task: Task) => {
    await apiFetch(`/tasks/${task.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: task.status === "completed" ? "not_started" : "completed" }),
    });
    onRefresh();
  };

  const score = analytics?.productivity_score ?? 0;

  return (
    <div className="space-y-6">
      {/* Greeting Header */}
      <div className="card-surface p-6 bg-gradient-to-r from-indigo-500/12 via-[var(--bg-card)] to-cyan-500/12 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <p className="text-xs font-medium text-indigo-500 uppercase tracking-wider">
            {briefing?.date_label || new Date().toDateString()} • {nowStr}
          </p>
          <h1 className="text-2xl md:text-3xl font-bold mt-1">
            {timeGreeting}, {user.full_name || user.username}
          </h1>
          <p className="text-sm text-muted mt-1 flex items-center gap-1.5">
            <Sparkles className="w-4 h-4 text-cyan-400 shrink-0" />
            {analytics?.daily_motivation || "Ready to organize your day with clarity and focus."}
          </p>
          {todayIntention?.raw_text && (
            <p className="text-xs text-indigo-500 mt-1.5 cursor-pointer" onClick={() => onNavigate("my-day")}>
              Today&apos;s Intention ({todayIntention.completion_percentage}%): {todayIntention.raw_text.slice(0, 120)}
            </p>
          )}
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-3 px-4 py-2.5 rounded-2xl surface-sub">
            <div className="relative w-12 h-12 flex items-center justify-center">
              <svg className="w-12 h-12 -rotate-90" viewBox="0 0 36 36">
                <path
                  d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                  fill="none"
                  stroke="rgba(148,163,184,0.2)"
                  strokeWidth="3.2"
                />
                <path
                  d="M18 2.0845 a 15.9155 15.9155 0 0 1 0 31.831 a 15.9155 15.9155 0 0 1 0 -31.831"
                  fill="none"
                  stroke="#6366f1"
                  strokeWidth="3.2"
                  strokeDasharray={`${score}, 100`}
                />
              </svg>
              <span className="absolute text-xs font-bold">{score}%</span>
            </div>
            <div>
              <p className="text-xs font-semibold">Productivity</p>
              <p className="text-[11px] text-muted">Overall score</p>
            </div>
          </div>
          <button
            onClick={onQuickAdd}
            className="px-4 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium flex items-center gap-2 shadow-lg shadow-indigo-600/25"
          >
            <Plus className="w-4 h-4" /> Quick Add
          </button>
        </div>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div onClick={() => onNavigate("tasks")} className="card-surface p-4 cursor-pointer hover:border-indigo-500/50 transition">
          <div className="flex items-center justify-between text-muted text-xs">
            <span>Task Completion</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-bold mt-2">
            {analytics?.tasks.completed ?? 0} / {analytics?.tasks.total ?? tasks.length}
          </p>
          <p className="text-xs text-muted mt-1">{analytics?.tasks.completion_rate ?? 0}% completed</p>
        </div>

        <div onClick={() => onNavigate("study")} className="card-surface p-4 cursor-pointer hover:border-indigo-500/50 transition">
          <div className="flex items-center justify-between text-muted text-xs">
            <span>Study Progress</span>
            <BookOpen className="w-4 h-4 text-indigo-400" />
          </div>
          <p className="text-2xl font-bold mt-2">
            {analytics?.study.completed_topics ?? 0} / {analytics?.study.total_topics ?? 0}
          </p>
          <p className="text-xs text-muted mt-1">
            {studyPlans.length} active plan(s) • {analytics?.study.completion_rate ?? 0}%
          </p>
        </div>

        <div onClick={() => onNavigate("reminders")} className="card-surface p-4 cursor-pointer hover:border-indigo-500/50 transition">
          <div className="flex items-center justify-between text-muted text-xs">
            <span>Active Reminders</span>
            <Bell className="w-4 h-4 text-amber-400" />
          </div>
          <p className="text-2xl font-bold mt-2">{upcomingReminders.length}</p>
          <p className="text-xs text-muted mt-1">Server-scheduled alerts</p>
        </div>

        <div onClick={() => onNavigate("focus")} className="card-surface p-4 cursor-pointer hover:border-indigo-500/50 transition">
          <div className="flex items-center justify-between text-muted text-xs">
            <span>Deep Focus</span>
            <Flame className="w-4 h-4 text-rose-400" />
          </div>
          <p className="text-2xl font-bold mt-2">{analytics?.focus.total_minutes ?? 0}m</p>
          <p className="text-xs text-muted mt-1">{analytics?.focus.sessions ?? 0} focus sessions</p>
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Today's Priorities */}
        <div className="card-surface p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-sm">Today&apos;s Priorities</h2>
            <button onClick={() => onNavigate("tasks")} className="text-xs text-indigo-400 flex items-center gap-1">
              View all <ArrowRight className="w-3 h-3" />
            </button>
          </div>
          <div className="space-y-2">
            {pendingPriorities.length === 0 ? (
              <p className="text-xs text-muted py-6 text-center">No pending tasks. Click Quick Add to create one!</p>
            ) : (
              pendingPriorities.map((t) => (
                <div key={t.id} className="flex items-center gap-3 p-2.5 rounded-xl surface-sub">
                  <input
                    type="checkbox"
                    checked={t.status === "completed"}
                    onChange={() => toggleTaskDone(t)}
                    className="w-4 h-4 rounded accent-indigo-600 cursor-pointer"
                  />
                  <div className="min-w-0 flex-1">
                    <p className="text-sm font-medium truncate">{t.title}</p>
                    <p className="text-[11px] text-muted">
                      {t.priority.toUpperCase()} • {t.estimated_minutes}m
                    </p>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Daily Timeline */}
        <div className="card-surface p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-sm">Daily Timeline</h2>
            <button onClick={() => onNavigate("my-day")} className="text-xs text-indigo-400 flex items-center gap-1">
              My Day <ArrowRight className="w-3 h-3" />
            </button>
          </div>
          <div className="space-y-2.5">
            {!briefing || briefing.timeline.length === 0 ? (
              <p className="text-xs text-muted py-6 text-center">No scheduled timeline events for today.</p>
            ) : (
              briefing.timeline.slice(0, 6).map((item) => (
                <div key={`${item.kind}-${item.id}`} className="flex items-center gap-3 p-2.5 rounded-xl surface-sub">
                  <span className="text-xs font-mono text-cyan-400 w-12 shrink-0">{item.time}</span>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm truncate">{item.title}</p>
                    <span className="text-[10px] uppercase text-muted">{item.kind}</span>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Upcoming Reminders */}
        <div className="card-surface p-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-semibold text-sm">Upcoming Reminders</h2>
            <button onClick={() => onNavigate("reminders")} className="text-xs text-indigo-400 flex items-center gap-1">
              Manage <ArrowRight className="w-3 h-3" />
            </button>
          </div>
          <div className="space-y-2.5">
            {upcomingReminders.length === 0 ? (
              <p className="text-xs text-muted py-6 text-center">No active reminders scheduled.</p>
            ) : (
              upcomingReminders.map((r) => (
                <div key={r.id} className="flex items-center justify-between gap-2 p-2.5 rounded-xl surface-sub">
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate">{r.title}</p>
                    <p className="text-[11px] text-muted flex items-center gap-1">
                      <Clock className="w-3 h-3" /> {r.reminder_date} at {r.exact_time}
                      {r.repeat_interval_type !== "none" ? ` • Every ${r.repeat_interval_value || 1} ${r.repeat_interval_type}` : ""}
                    </p>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
