"use client";

import React, { useEffect, useState } from "react";
import {
  Bell,
  Check,
  Clock,
  ExternalLink,
  X,
  CheckCheck,
  Trash2,
  Search,
  History,
} from "lucide-react";
import { apiFetch } from "@/lib/api";
import { requestNotificationPermission } from "@/lib/notifications";
import type { NotificationLog } from "@/lib/types";

interface NotificationCenterProps {
  open: boolean;
  onClose: () => void;
  logs: NotificationLog[];
  permissionStatus: string;
  onRefresh: () => void;
  onNavigate: (view: string) => void;
}

export function NotificationCenter({
  open,
  onClose,
  logs,
  permissionStatus,
  onRefresh,
  onNavigate,
}: NotificationCenterProps) {
  const [tab, setTab] = useState<"active" | "history">("active");
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState("all");
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [localLogs, setLocalLogs] = useState<NotificationLog[]>(logs);
  const [historyLogs, setHistoryLogs] = useState<NotificationLog[]>([]);
  const [snoozePickerId, setSnoozePickerId] = useState<string | null>(null);
  const [customSnoozeMin, setCustomSnoozeMin] = useState(20);
  const [confirmClearHistory, setConfirmClearHistory] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  useEffect(() => {
    setLocalLogs(logs.filter((l) => l.status !== "dismissed"));
  }, [logs]);

  const loadHistory = async () => {
    const res = await apiFetch<NotificationLog[]>("/notifications/logs?status_filter=history&limit=100");
    setHistoryLogs(res);
  };

  useEffect(() => {
    if (open && tab === "history") {
      loadHistory().catch(() => undefined);
    }
  }, [open, tab]);

  if (!open) return null;

  const handleAction = async (log: NotificationLog, action: string, snoozeMinutes?: number) => {
    setErrorMsg("");
    const prevLogs = localLogs;
    // Optimistic UI update for immediate responsiveness
    if (action === "dismiss" || action === "complete" || action === "done" || action === "snooze") {
      setLocalLogs((cur) => cur.filter((x) => x.id !== log.id));
    } else if (action === "acknowledge") {
      setLocalLogs((cur) =>
        cur.map((x) => (x.id === log.id ? { ...x, status: "acknowledged", action_taken: "acknowledge", is_read: true } : x))
      );
    }

    try {
      const res = await apiFetch<{ view?: string }>(`/notifications/logs/${log.id}/action`, {
        method: "POST",
        body: JSON.stringify({ action, snooze_minutes: snoozeMinutes ?? null }),
      });
      setSnoozePickerId(null);
      if (action === "open") {
        const target = res.view || String(log.payload?.route || "tasks").replace(/^\//, "");
        onNavigate(target.startsWith("my-day") ? "my-day" : target);
        onClose();
      }
      onRefresh();
      if (tab === "history") await loadHistory();
    } catch {
      // Rollback on failure
      setLocalLogs(prevLogs);
      setErrorMsg("Action failed. Please try again.");
    }
  };

  const markAllRead = async () => {
    await apiFetch("/notifications/logs/read-all", { method: "POST" });
    onRefresh();
  };

  const dismissAll = async () => {
    const prev = localLogs;
    setLocalLogs([]);
    try {
      await apiFetch("/notifications/logs/dismiss-all", { method: "POST" });
      onRefresh();
    } catch {
      setLocalLogs(prev);
      setErrorMsg("Failed to dismiss all notifications.");
    }
  };

  const clearHistory = async () => {
    await apiFetch("/notifications/history", { method: "DELETE" });
    setConfirmClearHistory(false);
    setHistoryLogs([]);
    onRefresh();
  };

  const sourceList = tab === "active" ? localLogs : historyLogs;
  const filtered = sourceList.filter((l) => {
    if (unreadOnly && l.is_read) return false;
    if (typeFilter !== "all" && l.channel !== typeFilter && l.payload?.notification_type !== typeFilter) return false;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      if (!l.title.toLowerCase().includes(q) && !l.body.toLowerCase().includes(q)) return false;
    }
    return true;
  });

  const getOpenLabel = (log: NotificationLog) => {
    const ntype = String(log.payload?.notification_type || log.channel);
    if (ntype === "morning_briefing") return "Open My Day";
    if (ntype === "evening_review") return "Start Review";
    if (ntype === "study_reminder") return "Open Study Plan";
    if (ntype === "note_reminder") return "Open Note";
    if (ntype === "task_reminder") return "Open Task";
    return "Open";
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs" onClick={onClose}>
      <div
        className="w-full max-w-md h-full drawer-surface border-l p-4 sm:p-5 pt-safe pb-safe flex flex-col shadow-2xl overflow-x-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between pb-3 border-b border-theme">
          <div className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-indigo-400" />
            <h2 className="font-semibold">Notification Center</h2>
          </div>
          <div className="flex items-center gap-1.5">
            <button onClick={markAllRead} className="text-xs px-2 py-1 rounded-lg btn-secondary flex items-center gap-1">
              <CheckCheck className="w-3.5 h-3.5" /> Read all
            </button>
            {tab === "active" && localLogs.length > 0 && (
              <button onClick={dismissAll} className="text-xs px-2 py-1 rounded-lg btn-secondary">
                Clear All
              </button>
            )}
            <button onClick={onClose} className="p-1.5 rounded-lg btn-secondary border-0">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Active vs History Tabs */}
        <div className="flex items-center gap-2 mt-3">
          <button
            onClick={() => setTab("active")}
            className={`flex-1 py-1.5 rounded-lg text-xs font-medium ${tab === "active" ? "bg-indigo-600 text-white" : "btn-secondary"}`}
          >
            Active ({localLogs.length})
          </button>
          <button
            onClick={() => setTab("history")}
            className={`flex-1 py-1.5 rounded-lg text-xs font-medium flex items-center justify-center gap-1 ${tab === "history" ? "bg-indigo-600 text-white" : "btn-secondary"}`}
          >
            <History className="w-3.5 h-3.5" /> History
          </button>
        </div>

        {/* Search & Filters */}
        <div className="mt-2.5 space-y-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search notifications..."
              className="w-full pl-8 pr-2.5 py-1.5 rounded-lg text-xs"
            />
          </div>
          <div className="flex items-center justify-between gap-2 text-xs">
            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="px-2 py-1 rounded-lg text-xs">
              <option value="all">All Types</option>
              <option value="morning_briefing">Morning Briefing</option>
              <option value="daily_intention">Daily Intention</option>
              <option value="evening_review">Nightly Review</option>
              <option value="study_reminder">Study Reminder</option>
              <option value="task_reminder">Task Reminder</option>
              <option value="note_reminder">Note Reminder</option>
            </select>
            <label className="flex items-center gap-1.5 text-[11px] text-muted">
              <input type="checkbox" checked={unreadOnly} onChange={(e) => setUnreadOnly(e.target.checked)} />
              Unread only
            </label>
          </div>
        </div>

        {tab === "history" && (
          <div className="mt-2 flex items-center justify-between p-2 rounded-lg surface-sub text-[11px]">
            <span className="text-muted">Clearing history never deletes tasks or reminders.</span>
            {!confirmClearHistory ? (
              <button onClick={() => setConfirmClearHistory(true)} className="text-rose-500 flex items-center gap-1">
                <Trash2 className="w-3 h-3" /> Clear
              </button>
            ) : (
              <div className="flex items-center gap-1">
                <button onClick={clearHistory} className="px-2 py-0.5 rounded bg-rose-600 text-white">Confirm</button>
                <button onClick={() => setConfirmClearHistory(false)} className="px-2 py-0.5 rounded btn-secondary">Cancel</button>
              </div>
            )}
          </div>
        )}

        <div className="my-2.5 p-2.5 rounded-xl surface-sub flex items-center justify-between">
          <div>
            <p className="text-xs font-medium">Push Permission: {permissionStatus}</p>
            <p className="text-[11px] text-muted">Web Push + Capacitor native alerts</p>
          </div>
          {permissionStatus !== "granted" && (
            <button
              onClick={async () => {
                await requestNotificationPermission();
                onRefresh();
              }}
              className="px-3 py-1 rounded-lg bg-indigo-600 text-white text-xs font-medium"
            >
              Enable
            </button>
          )}
        </div>

        {errorMsg && <p className="text-xs text-rose-500 mb-2">{errorMsg}</p>}

        <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
          {filtered.length === 0 ? (
            <p className="text-sm text-muted text-center py-12">
              {tab === "active" ? "No active notifications." : "No historical notifications."}
            </p>
          ) : (
            filtered.map((log) => (
              <div
                key={log.id}
                className={`p-3.5 rounded-xl border transition ${
                  log.is_read ? "surface-sub" : "bg-indigo-500/10 border-indigo-500/40"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="flex items-center gap-1.5">
                      <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full btn-secondary">
                        {String(log.payload?.notification_type || log.channel).replace(/_/g, " ")}
                      </span>
                      {log.status === "acknowledged" && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-500">
                          Acknowledged
                        </span>
                      )}
                    </div>
                    <h3 className="text-sm font-medium mt-1.5">{log.title}</h3>
                  </div>
                  <span className="text-[10px] text-muted">
                    {new Date(log.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                </div>
                <p className="text-xs text-muted mt-1 whitespace-pre-line line-clamp-4">{log.body}</p>

                {tab === "active" && (
                  <div className="space-y-2 mt-3">
                    <div className="flex flex-wrap gap-1.5">
                      <button
                        onClick={() => handleAction(log, "open")}
                        className="px-2.5 py-1 rounded-md bg-indigo-600 text-white text-[11px] flex items-center gap-1"
                      >
                        <ExternalLink className="w-3 h-3" /> {getOpenLabel(log)}
                      </button>
                      {(log.reminder_id || log.task_id) && (
                        <button
                          onClick={() => handleAction(log, "complete")}
                          className="px-2 py-1 rounded-md bg-emerald-500/15 text-emerald-500 text-[11px] flex items-center gap-1"
                        >
                          <Check className="w-3 h-3" /> Done
                        </button>
                      )}
                      {log.status !== "acknowledged" && (
                        <button
                          onClick={() => handleAction(log, "acknowledge")}
                          className="px-2 py-1 rounded-md btn-secondary text-[11px]"
                        >
                          Acknowledge
                        </button>
                      )}
                      <button
                        onClick={() => setSnoozePickerId(snoozePickerId === log.id ? null : log.id)}
                        className="px-2 py-1 rounded-md bg-amber-500/15 text-amber-500 text-[11px] flex items-center gap-1"
                      >
                        <Clock className="w-3 h-3" /> Snooze
                      </button>
                      <button
                        onClick={() => handleAction(log, "dismiss")}
                        className="px-2 py-1 rounded-md btn-secondary text-muted text-[11px]"
                      >
                        Dismiss
                      </button>
                    </div>

                    {snoozePickerId === log.id && (
                      <div className="p-2 rounded-lg surface-sub flex flex-wrap items-center gap-1.5 text-[11px]">
                        {[5, 10, 15, 30, 60].map((m) => (
                          <button
                            key={m}
                            onClick={() => handleAction(log, "snooze", m)}
                            className="px-2 py-0.5 rounded btn-secondary"
                          >
                            {m === 60 ? "1h" : `${m}m`}
                          </button>
                        ))}
                        <input
                          type="number"
                          min={1}
                          max={1440}
                          value={customSnoozeMin}
                          onChange={(e) => setCustomSnoozeMin(Number(e.target.value) || 10)}
                          className="w-14 px-1.5 py-0.5 rounded text-[11px]"
                        />
                        <button
                          onClick={() => handleAction(log, "snooze", customSnoozeMin)}
                          className="px-2 py-0.5 rounded bg-amber-500 text-slate-950 font-semibold"
                        >
                          Custom
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
