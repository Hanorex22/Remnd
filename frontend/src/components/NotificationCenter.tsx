"use client";

import React from "react";
import { Bell, Check, Clock, RotateCcw, ExternalLink, X, CheckCheck } from "lucide-react";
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
  if (!open) return null;

  const handleAction = async (log: NotificationLog, action: string) => {
    if (log.channel === "morning_briefing" && action === "acknowledge") {
      await apiFetch("/briefings/morning/acknowledge", { method: "POST" });
    } else if (log.channel === "morning_briefing" && action === "open") {
      await apiFetch("/briefings/morning/open", { method: "POST" });
      onNavigate("my-day");
      onClose();
    } else if (log.reminder_id && action !== "open") {
      await apiFetch(`/reminders/${log.reminder_id}/action`, {
        method: "POST",
        body: JSON.stringify({ action }),
      });
    } else {
      await apiFetch(`/notifications/logs/${log.id}/read`, { method: "POST" });
    }
    if (action === "open" && log.channel !== "morning_briefing") {
      onNavigate(log.channel === "evening_review" ? "my-day" : "tasks");
      onClose();
    }
    onRefresh();
  };

  const markAllRead = async () => {
    await apiFetch("/notifications/logs/read-all", { method: "POST" });
    onRefresh();
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-xs">
      <div className="w-full max-w-md h-full drawer-surface border-l p-5 flex flex-col shadow-2xl">
        <div className="flex items-center justify-between pb-4 border-b border-theme">
          <div className="flex items-center gap-2">
            <Bell className="w-5 h-5 text-indigo-400" />
            <h2 className="font-semibold">Notification Center</h2>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={markAllRead}
              className="text-xs px-2.5 py-1 rounded-lg btn-secondary flex items-center gap-1"
            >
              <CheckCheck className="w-3.5 h-3.5" /> Read all
            </button>
            <button onClick={onClose} className="p-1.5 rounded-lg btn-secondary border-0">
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        <div className="my-3 p-3 rounded-xl surface-sub flex items-center justify-between">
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
              className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs font-medium"
            >
              Enable
            </button>
          )}
        </div>

        <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
          {logs.length === 0 ? (
            <p className="text-sm text-muted text-center py-12">No notifications yet.</p>
          ) : (
            logs.map((log) => (
              <div
                key={log.id}
                className={`p-3.5 rounded-xl border transition ${
                  log.is_read ? "surface-sub" : "bg-indigo-500/10 border-indigo-500/40"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <span className="text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full btn-secondary">
                      {log.channel.replace("_", " ")}
                    </span>
                    <h3 className="text-sm font-medium mt-1.5">{log.title}</h3>
                  </div>
                  <span className="text-[10px] text-muted">
                    {new Date(log.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                  </span>
                </div>
                <p className="text-xs text-muted mt-1 whitespace-pre-line line-clamp-4">{log.body}</p>

                <div className="flex flex-wrap gap-1.5 mt-3">
                  {log.reminder_id && (
                    <>
                      <button
                        onClick={() => handleAction(log, "complete")}
                        className="px-2 py-1 rounded-md bg-emerald-500/15 text-emerald-500 text-[11px] flex items-center gap-1 hover:bg-emerald-500/25"
                      >
                        <Check className="w-3 h-3" /> Mark Completed
                      </button>
                      <button
                        onClick={() => handleAction(log, "snooze")}
                        className="px-2 py-1 rounded-md bg-amber-500/15 text-amber-500 text-[11px] flex items-center gap-1 hover:bg-amber-500/25"
                      >
                        <Clock className="w-3 h-3" /> Snooze
                      </button>
                      <button
                        onClick={() => handleAction(log, "remind_again")}
                        className="px-2 py-1 rounded-md bg-cyan-500/15 text-cyan-500 text-[11px] flex items-center gap-1 hover:bg-cyan-500/25"
                      >
                        <RotateCcw className="w-3 h-3" /> Remind Again
                      </button>
                    </>
                  )}
                  {log.channel === "morning_briefing" && log.action_taken !== "acknowledge" && (
                    <button
                      onClick={() => handleAction(log, "acknowledge")}
                      className="px-2 py-1 rounded-md bg-emerald-500/15 text-emerald-500 text-[11px] flex items-center gap-1 hover:bg-emerald-500/25"
                    >
                      <Check className="w-3 h-3" /> Acknowledge
                    </button>
                  )}
                  <button
                    onClick={() => handleAction(log, "open")}
                    className="px-2 py-1 rounded-md btn-secondary text-[11px] flex items-center gap-1"
                  >
                    <ExternalLink className="w-3 h-3" /> Open
                  </button>
                  <button
                    onClick={() => handleAction(log, "dismiss")}
                    className="px-2 py-1 rounded-md btn-secondary text-muted text-[11px]"
                  >
                    Dismiss
                  </button>
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
