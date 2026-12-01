"use client";

import React, { useEffect, useState } from "react";
import { Timer, Play, Pause, CheckSquare, RotateCcw } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { showBrowserNotification } from "@/lib/notifications";
import type { FocusSession, StudyPlan, Task } from "@/lib/types";

interface FocusViewProps {
  tasks: Task[];
  studyPlans: StudyPlan[];
  onRefresh: () => void;
}

export function FocusView({ tasks, studyPlans, onRefresh }: FocusViewProps) {
  const [sessionType, setSessionType] = useState<"focus" | "short_break" | "long_break" | "custom">("focus");
  const [customMins, setCustomMins] = useState(25);
  const [secondsLeft, setSecondsLeft] = useState(25 * 60);
  const [running, setRunning] = useState(false);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState("");
  const [selectedTopicId, setSelectedTopicId] = useState("");
  const [sessions, setSessions] = useState<FocusSession[]>([]);

  const studyTopics = studyPlans.flatMap((p) => p.subjects.flatMap((s) => s.topics));

  const loadSessions = async () => {
    const data = await apiFetch<FocusSession[]>("/focus/sessions");
    setSessions(data);
  };

  useEffect(() => {
    loadSessions().catch(() => undefined);
  }, []);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => {
      setSecondsLeft((prev) => {
        if (prev <= 1) {
          setRunning(false);
          completeSession();
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(id);
  }, [running, activeSessionId]);

  const selectPreset = (type: typeof sessionType, mins: number) => {
    setRunning(false);
    setSessionType(type);
    setCustomMins(mins);
    setSecondsLeft(mins * 60);
  };

  const startOrResume = async () => {
    if (!activeSessionId) {
      const fs = await apiFetch<FocusSession>("/focus/start", {
        method: "POST",
        body: JSON.stringify({
          task_id: selectedTaskId || null,
          study_topic_id: selectedTopicId || null,
          session_type: sessionType,
          planned_minutes: customMins,
        }),
      });
      setActiveSessionId(fs.id);
    }
    setRunning(true);
  };

  const completeSession = async () => {
    if (activeSessionId) {
      const elapsedMins = Math.max(1, Math.round((customMins * 60 - secondsLeft) / 60) || customMins);
      await apiFetch(`/focus/${activeSessionId}/finish`, {
        method: "POST",
        body: JSON.stringify({ actual_minutes: elapsedMins, status: "completed" }),
      });
      setActiveSessionId(null);
      showBrowserNotification("Focus Session Complete!", `Great work completing ${elapsedMins} minutes.`);
      await loadSessions();
      onRefresh();
    }
    setRunning(false);
    setSecondsLeft(customMins * 60);
  };

  const mm = String(Math.floor(secondsLeft / 60)).padStart(2, "0");
  const ss = String(secondsLeft % 60).padStart(2, "0");
  const todayTotal = sessions
    .filter((s) => s.status === "completed" && s.started_at.slice(0, 10) === new Date().toISOString().slice(0, 10))
    .reduce((acc, s) => acc + s.actual_minutes, 0);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      <div className="lg:col-span-7 card-surface p-8 flex flex-col items-center justify-center space-y-6">
        <div className="flex flex-wrap gap-2">
          <button onClick={() => selectPreset("focus", 25)} className={`px-3 py-1.5 rounded-lg text-xs ${sessionType === "focus" ? "bg-indigo-600 text-white" : "btn-secondary"}`}>25m Focus</button>
          <button onClick={() => selectPreset("short_break", 5)} className={`px-3 py-1.5 rounded-lg text-xs ${sessionType === "short_break" ? "bg-emerald-600 text-white" : "btn-secondary"}`}>5m Short Break</button>
          <button onClick={() => selectPreset("long_break", 15)} className={`px-3 py-1.5 rounded-lg text-xs ${sessionType === "long_break" ? "bg-cyan-600 text-white" : "btn-secondary"}`}>15m Long Break</button>
          <div className="flex items-center gap-1">
            <input
              type="number"
              min={1}
              max={180}
              value={customMins}
              onChange={(e) => selectPreset("custom", Number(e.target.value) || 25)}
              className="w-16 px-2 py-1.5 rounded-lg surface-sub text-xs"
            />
            <span className="text-xs text-muted">m</span>
          </div>
        </div>

        <div className="w-56 h-56 rounded-full border-8 border-indigo-500/30 surface-sub flex flex-col items-center justify-center shadow-inner">
          <Timer className="w-6 h-6 text-indigo-400 mb-2" />
          <span className="text-5xl font-bold font-mono tracking-tight">{mm}:{ss}</span>
          <span className="text-xs text-muted uppercase mt-2">{sessionType.replace("_", " ")}</span>
        </div>

        <div className="w-full max-w-md grid grid-cols-1 sm:grid-cols-2 gap-2">
          <select value={selectedTaskId} onChange={(e) => setSelectedTaskId(e.target.value)} className="px-3 py-2 rounded-xl surface-sub text-xs">
            <option value="">Link Task (optional)</option>
            {tasks.filter((t) => t.status !== "completed").map((t) => (
              <option key={t.id} value={t.id}>{t.title}</option>
            ))}
          </select>
          <select value={selectedTopicId} onChange={(e) => setSelectedTopicId(e.target.value)} className="px-3 py-2 rounded-xl surface-sub text-xs">
            <option value="">Link Study Topic (optional)</option>
            {studyTopics.filter((s) => !s.is_completed).map((s) => (
              <option key={s.id} value={s.id}>{s.title}</option>
            ))}
          </select>
        </div>

        <div className="flex gap-3">
          {!running ? (
            <button onClick={startOrResume} className="px-6 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium flex items-center gap-2">
              <Play className="w-4 h-4" /> {activeSessionId ? "Resume" : "Start Focus"}
            </button>
          ) : (
            <button onClick={() => setRunning(false)} className="px-6 py-2.5 rounded-xl bg-amber-600 text-white text-sm font-medium flex items-center gap-2">
              <Pause className="w-4 h-4" /> Pause
            </button>
          )}
          {activeSessionId && (
            <button onClick={completeSession} className="px-4 py-2.5 rounded-xl bg-emerald-600/20 border border-emerald-500/40 text-emerald-300 text-xs flex items-center gap-1.5">
              <CheckSquare className="w-4 h-4" /> Finish & Save
            </button>
          )}
          <button onClick={() => selectPreset(sessionType, customMins)} className="p-2.5 rounded-xl btn-secondary text-muted">
            <RotateCcw className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="lg:col-span-5 card-surface p-6 space-y-4">
        <div>
          <h3 className="font-semibold text-sm">Daily Focus Stats</h3>
          <p className="text-2xl font-bold mt-1 text-indigo-400">{todayTotal} minutes focused today</p>
        </div>
        <h4 className="text-xs font-semibold uppercase text-muted pt-2 border-t border-theme">Recent Focus Sessions (Saved in Work History)</h4>
        <div className="space-y-2 max-h-80 overflow-y-auto">
          {sessions.map((s) => (
            <div key={s.id} className="p-3 rounded-xl surface-sub flex justify-between text-xs">
              <span>{s.session_type.replace("_", " ")} • {s.status}</span>
              <span className="font-mono text-muted">{s.actual_minutes || s.planned_minutes}m</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
