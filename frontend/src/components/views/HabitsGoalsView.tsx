"use client";

import React, { useEffect, useState } from "react";
import { Flame, Target, Plus, CheckCircle2, Trash2 } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DeleteButton, PendingDeleteTarget } from "@/components/DeleteSystem";
import type { Goal, Habit } from "@/lib/types";

interface HabitsGoalsViewProps {
  onRequestDelete?: (target: PendingDeleteTarget) => void;
}

export function HabitsGoalsView({ onRequestDelete }: HabitsGoalsViewProps) {
  const [habits, setHabits] = useState<Habit[]>([]);
  const [goals, setGoals] = useState<Goal[]>([]);
  const [habitTitle, setHabitTitle] = useState("");
  const [habitFreq, setHabitFreq] = useState("daily");
  const [goalTitle, setGoalTitle] = useState("");
  const [goalDate, setGoalDate] = useState("");
  const [goalTarget, setGoalTarget] = useState(100);

  const todayStr = new Date().toISOString().slice(0, 10);
  const last14Days = Array.from({ length: 14 }, (_, i) => {
    const d = new Date();
    d.setDate(d.getDate() - (13 - i));
    return d.toISOString().slice(0, 10);
  });

  const loadAll = async () => {
    const [h, g] = await Promise.all([apiFetch<Habit[]>("/habits"), apiFetch<Goal[]>("/goals")]);
    setHabits(h);
    setGoals(g);
  };

  useEffect(() => {
    loadAll().catch(() => undefined);
  }, []);

  const createHabit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!habitTitle.trim()) return;
    await apiFetch("/habits", {
      method: "POST",
      body: JSON.stringify({ title: habitTitle.trim(), frequency: habitFreq }),
    });
    setHabitTitle("");
    await loadAll();
  };

  const toggleHabitDay = async (habitId: string, logDate: string, currentlyDone: boolean) => {
    await apiFetch(`/habits/${habitId}/log`, {
      method: "POST",
      body: JSON.stringify({ log_date: logDate, completed: !currentlyDone }),
    });
    await loadAll();
  };

  const createGoal = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!goalTitle.trim()) return;
    await apiFetch("/goals", {
      method: "POST",
      body: JSON.stringify({ title: goalTitle.trim(), target_date: goalDate || null, target_value: goalTarget }),
    });
    setGoalTitle("");
    await loadAll();
  };

  const incrementGoal = async (g: Goal) => {
    const next = Math.min(g.target_value, g.current_value + Math.max(1, Math.round(g.target_value * 0.1)));
    await apiFetch(`/goals/${g.id}`, {
      method: "PATCH",
      body: JSON.stringify({ current_value: next, status: next >= g.target_value ? "completed" : "active" }),
    });
    await loadAll();
  };

  return (
    <div className="space-y-6">
      {/* Habits */}
      <div className="card-surface p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Flame className="w-5 h-5 text-emerald-400" />
          <h2 className="font-semibold text-base">Habit Tracker & Streaks (14-Day Completion Calendar)</h2>
        </div>

        <form onSubmit={createHabit} className="flex flex-wrap gap-2">
          <input
            type="text"
            value={habitTitle}
            onChange={(e) => setHabitTitle(e.target.value)}
            placeholder="New habit (e.g. Study Python, Exercise, Drink Water)..."
            className="flex-1 min-w-[200px] px-3 py-2 rounded-xl surface-sub text-xs"
          />
          <select value={habitFreq} onChange={(e) => setHabitFreq(e.target.value)} className="px-3 py-2 rounded-xl surface-sub text-xs">
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="custom">Custom</option>
          </select>
          <button type="submit" className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-medium flex items-center gap-1">
            <Plus className="w-4 h-4" /> Add Habit
          </button>
        </form>

        <div className="space-y-3">
          {habits.map((h) => {
            const doneSet = new Set(h.completed_dates || []);
            const doneToday = doneSet.has(todayStr);
            const missedDays = last14Days.filter((d) => d < todayStr && !doneSet.has(d)).length;
            return (
              <div key={h.id} className="p-4 rounded-xl surface-sub space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-semibold">{h.title}</h3>
                    <p className="text-[11px] text-muted">
                      Current Streak: <strong className="text-emerald-400">{h.current_streak}d</strong> • Best: {h.best_streak}d • Missed (14d): {missedDays}
                    </p>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      onClick={() => toggleHabitDay(h.id, todayStr, doneToday)}
                      className={`px-3 py-1.5 rounded-lg text-xs flex items-center gap-1.5 ${
                        doneToday ? "bg-emerald-600 text-white" : "btn-secondary "
                      }`}
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> {doneToday ? "Done Today" : "Mark Today"}
                    </button>
                    <DeleteButton
                      compact
                      title={`Delete habit "${h.title}"`}
                      onClick={() => {
                        if (onRequestDelete) {
                          onRequestDelete({ id: h.id, item_type: "habit", name: h.title });
                        } else {
                          apiFetch(`/habits/${h.id}`, { method: "DELETE" }).then(loadAll);
                        }
                      }}
                    />
                  </div>
                </div>
                <div className="flex items-center gap-1.5 flex-wrap">
                  {last14Days.map((d) => {
                    const ok = doneSet.has(d);
                    return (
                      <button
                        key={d}
                        title={d}
                        onClick={() => toggleHabitDay(h.id, d, ok)}
                        className={`w-6 h-6 rounded text-[10px] font-mono ${
                          ok ? "bg-emerald-500 text-slate-950 font-bold" : "btn-secondary text-muted"
                        }`}
                      >
                        {d.slice(8)}
                      </button>
                    );
                  })}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Long-Term Goals & Deadline Countdowns */}
      <div className="card-surface p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Target className="w-5 h-5 text-indigo-400" />
          <h2 className="font-semibold text-base">Personal Goals & Deadline Countdowns</h2>
        </div>

        <form onSubmit={createGoal} className="flex flex-wrap gap-2">
          <input type="text" value={goalTitle} onChange={(e) => setGoalTitle(e.target.value)} placeholder="Goal title..." className="flex-1 min-w-[180px] px-3 py-2 rounded-xl surface-sub text-xs" />
          <input type="date" value={goalDate} onChange={(e) => setGoalDate(e.target.value)} className="px-3 py-2 rounded-xl surface-sub text-xs" />
          <input type="number" min={1} value={goalTarget} onChange={(e) => setGoalTarget(Number(e.target.value))} className="w-24 px-3 py-2 rounded-xl surface-sub text-xs" />
          <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-medium">
            + Add Goal
          </button>
        </form>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {goals.map((g) => {
            const pct = Math.min(100, Math.round((g.current_value / g.target_value) * 100));
            const daysLeft = g.target_date
              ? Math.ceil((new Date(g.target_date).getTime() - Date.now()) / 86400000)
              : null;
            return (
              <div key={g.id} className="p-4 rounded-xl surface-sub space-y-2">
                <div className="flex justify-between items-center gap-2">
                  <h3 className="text-sm font-semibold truncate">{g.title}</h3>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-xs text-indigo-500">{pct}%</span>
                    {onRequestDelete && (
                      <DeleteButton
                        compact
                        title={`Delete goal "${g.title}"`}
                        onClick={() => onRequestDelete({ id: g.id, item_type: "goal", name: g.title })}
                      />
                    )}
                  </div>
                </div>
                <div className="h-2 rounded-full btn-secondary overflow-hidden">
                  <div className="h-full bg-indigo-500" style={{ width: `${pct}%` }} />
                </div>
                <div className="flex justify-between items-center text-[11px] text-muted">
                  <span>
                    {g.current_value}/{g.target_value} {g.unit}
                    {daysLeft !== null ? ` • ${daysLeft >= 0 ? `${daysLeft}d remaining` : "Past deadline"}` : ""}
                  </span>
                  <button onClick={() => incrementGoal(g)} className="px-2.5 py-1 rounded btn-secondary ">
                    + Progress
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
