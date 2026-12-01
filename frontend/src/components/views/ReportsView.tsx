"use client";

import React, { useEffect, useState } from "react";
import { BarChart3, Sparkles, AlertTriangle, CheckCircle2 } from "lucide-react";
import { apiFetch } from "@/lib/api";

export function ReportsView() {
  const [report, setReport] = useState<{
    productivity_score: number;
    daily_motivation: string;
    tasks: { total: number; completed: number; completion_rate: number };
    study: { total_topics: number; completed_topics: number; completion_rate: number };
    focus: { sessions: number; total_minutes: number };
    weekly_completed_count: number;
    monthly_completed_count: number;
    category_minutes_30d: Record<string, number>;
    weekly_ai_report: string;
    monthly_ai_report: string;
  } | null>(null);
  const [scheduler, setScheduler] = useState<{
    total_queued_minutes: number;
    is_overloaded: boolean;
    recommended_order: Array<{ task_id: string; title: string; priority: string; estimated_minutes: number; recommended_window: string }>;
    suggestions: string[];
  } | null>(null);

  useEffect(() => {
    apiFetch<typeof report>("/reports/analytics").then(setReport).catch(() => undefined);
    apiFetch<typeof scheduler>("/scheduler/recommendations").then(setScheduler).catch(() => undefined);
  }, []);

  if (!report) return <div className="card-surface p-8 text-sm text-muted">Loading analytics...</div>;

  const maxCatMins = Math.max(1, ...Object.values(report.category_minutes_30d));

  return (
    <div className="space-y-6">
      <div className="card-surface p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <BarChart3 className="w-6 h-6 text-indigo-400" />
          <div>
            <h2 className="font-semibold text-base">Reports, Analytics & Smart AI Scheduler</h2>
            <p className="text-xs text-muted">{report.daily_motivation}</p>
          </div>
        </div>
        <div className="px-4 py-2 rounded-xl bg-indigo-950/60 border border-indigo-500/40">
          <span className="text-xs text-indigo-300">Productivity Score: </span>
          <span className="text-lg font-bold text-white">{report.productivity_score}/100</span>
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="card-surface p-5 space-y-2">
          <h3 className="font-semibold text-sm flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-cyan-400" /> Weekly AI Report
          </h3>
          <p className="text-xs text-muted leading-relaxed">{report.weekly_ai_report}</p>
        </div>
        <div className="card-surface p-5 space-y-2">
          <h3 className="font-semibold text-sm flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-indigo-400" /> Monthly AI Report
          </h3>
          <p className="text-xs text-muted leading-relaxed">{report.monthly_ai_report}</p>
        </div>
      </div>

      <div className="card-surface p-5 space-y-3">
        <h3 className="font-semibold text-sm">30-Day Time Distribution by Category</h3>
        {Object.keys(report.category_minutes_30d).length === 0 ? (
          <p className="text-xs text-muted">Complete tasks or study sessions to populate charts.</p>
        ) : (
          <div className="space-y-2.5">
            {Object.entries(report.category_minutes_30d).map(([cat, mins]) => (
              <div key={cat} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span>{cat}</span>
                  <span className="text-muted">{mins}m</span>
                </div>
                <div className="h-2 rounded-full btn-secondary overflow-hidden">
                  <div className="h-full bg-indigo-500" style={{ width: `${Math.round((mins / maxCatMins) * 100)}%` }} />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {scheduler && (
        <div className="card-surface p-5 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="font-semibold text-sm">Smart AI Scheduler – Optimal Task Order</h3>
            {scheduler.is_overloaded ? (
              <span className="text-xs text-amber-400 flex items-center gap-1">
                <AlertTriangle className="w-4 h-4" /> Overloaded ({scheduler.total_queued_minutes}m)
              </span>
            ) : (
              <span className="text-xs text-emerald-400 flex items-center gap-1">
                <CheckCircle2 className="w-4 h-4" /> Balanced ({scheduler.total_queued_minutes}m)
              </span>
            )}
          </div>
          {scheduler.suggestions.map((s, i) => (
            <p key={i} className="text-xs text-muted">{s}</p>
          ))}
          <div className="space-y-2 pt-2">
            {scheduler.recommended_order.map((item, idx) => (
              <div key={item.task_id} className="flex items-center justify-between p-2.5 rounded-xl surface-sub text-xs">
                <span>
                  {idx + 1}. <strong>{item.title}</strong> ({item.priority})
                </span>
                <span className="text-cyan-400 font-mono">{item.recommended_window} • {item.estimated_minutes}m</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
