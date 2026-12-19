"use client";

import React, { useEffect, useState } from "react";
import { Sun, Moon, Send, ArrowRight, CheckCircle2, Calendar, SkipForward, Trash2, GitBranch, Check, Sparkles, AlertTriangle } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface MyDayViewProps {
  onNavigate: (view: string) => void;
  onRefresh: () => void;
}

export function MyDayView({ onNavigate, onRefresh }: MyDayViewProps) {
  const [tab, setTab] = useState<"morning" | "evening">("morning");
  const [morning, setMorning] = useState<{
    greeting: string;
    date: string;
    date_label: string;
    briefing_text: string;
    total_planned: number;
    timeline: Array<{ id: string; kind: string; title: string; time: string }>;
    carried_forward: Array<{ id: string; title: string }>;
    habit_activities: Array<{ id: string; title: string; streak: number }>;
    morning_acknowledged?: boolean;
    morning_opened?: boolean;
  } | null>(null);
  const [evening, setEvening] = useState<{
    review_date: string;
    total_planned: number;
    completed_count: number;
    incomplete_count: number;
    partial_count: number;
    completion_percentage: number;
    total_study_minutes: number;
    focus_sessions_count: number;
    habits_completed_count: number;
    activities: Array<{ id: string; item_type: string; title: string; review_status: string; priority?: string; estimated_minutes?: number }>;
    unfinished_suggestions: Array<{ id: string; item_type: string; title: string }>;
    saved_review: {
      accomplishments: string;
      difficulties: string;
      improvements: string;
      carry_forward_notes: string;
      checkpoint_answers?: Record<string, string>;
      carry_forward_selections?: Array<Record<string, unknown>>;
      approved_next_day_schedule?: Array<Record<string, unknown>>;
      is_completed?: boolean;
    };
  } | null>(null);

  const [accomplishments, setAccomplishments] = useState("");
  const [difficulties, setDifficulties] = useState("");
  const [improvements, setImprovements] = useState("");
  const [carryNotes, setCarryNotes] = useState("");
  const [statusMap, setStatusMap] = useState<Record<string, string>>({});
  const [remainingMap, setRemainingMap] = useState<Record<string, string>>({});
  const [checkpoints, setCheckpoints] = useState<Record<string, string>>({});
  const [carrySelected, setCarrySelected] = useState<Record<string, boolean>>({});
  const [carryEdits, setCarryEdits] = useState<Record<string, { title: string; duration_minutes: number }>>({});
  const [proposedSchedule, setProposedSchedule] = useState<{
    target_date: string;
    existing_events: Array<{ title: string; start_time: string; end_time: string; source: string }>;
    proposed_slots: Array<{
      id: string;
      item_type: string;
      title: string;
      start_time: string;
      end_time: string;
      duration_minutes: number;
      remaining_work: string;
    }>;
    warnings: string[];
    has_insufficient_time: boolean;
  } | null>(null);
  const [feedback, setFeedback] = useState("");

  // Morning Daily Intention & Nightly Intention Review state
  const [intentionData, setIntentionData] = useState<{
    intention_date: string;
    intention: {
      id: string;
      raw_text: string;
      status: string;
      completion_percentage: number;
      goals: Array<{ id: string; title: string; description: string; status: string; carried_forward: boolean }>;
    } | null;
    study_suggestions: Array<{ id: string; title: string; minutes: number }>;
  } | null>(null);
  const [intentionText, setIntentionText] = useState("");
  const [intentionSuggestions, setIntentionSuggestions] = useState<Array<{
    title: string;
    description: string;
    priority: string;
    estimated_minutes: number;
    due_date: string;
    already_exists: boolean;
    selected?: boolean;
  }> | null>(null);
  const [intentionCarryIds, setIntentionCarryIds] = useState<Record<string, boolean>>({});

  const loadData = async () => {
    const [m, e, inten] = await Promise.all([
      apiFetch<NonNullable<typeof morning>>("/briefings/morning"),
      apiFetch<NonNullable<typeof evening>>("/briefings/evening"),
      apiFetch<NonNullable<typeof intentionData>>("/intentions/today"),
    ]);
    setMorning(m);
    setEvening(e);
    setIntentionData(inten);
    setIntentionText(inten.intention?.raw_text || "");
    setAccomplishments(e.saved_review.accomplishments || "");
    setDifficulties(e.saved_review.difficulties || "");
    setImprovements(e.saved_review.improvements || "");
    setCarryNotes(e.saved_review.carry_forward_notes || "");
    setCheckpoints(e.saved_review.checkpoint_answers || {});
    const map: Record<string, string> = {};
    const edits: Record<string, { title: string; duration_minutes: number }> = {};
    e.activities.forEach((a) => {
      const k = `${a.item_type}:${a.id}`;
      map[k] = a.review_status;
      edits[k] = { title: a.title, duration_minutes: a.estimated_minutes || 45 };
    });
    setStatusMap(map);
    setCarryEdits(edits);
  };

  useEffect(() => {
    loadData().catch(() => undefined);
  }, []);

  const dispatchBriefingNotification = async () => {
    await apiFetch("/briefings/morning/dispatch", { method: "POST" });
    setFeedback("Morning briefing dispatched to Notification Center.");
    onRefresh();
  };

  const handleOpenSchedule = async () => {
    await apiFetch("/briefings/morning/open", { method: "POST" });
    await loadData();
    onNavigate("calendar");
  };

  const handleAcknowledgeMorning = async () => {
    await apiFetch("/briefings/morning/acknowledge", { method: "POST" });
    setFeedback("Morning briefing acknowledged. Follow-up reminders stopped for today.");
    await loadData();
    onRefresh();
  };

  const submitEveningReview = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!evening) return;
    const activity_statuses = evening.activities.map((a) => {
      const k = `${a.item_type}:${a.id}`;
      return {
        ...a,
        review_status: statusMap[k] || a.review_status,
        remaining_work: remainingMap[k] || "",
      };
    });
    const carry_forward_selections = evening.activities
      .filter((a) => carrySelected[`${a.item_type}:${a.id}`])
      .map((a) => {
        const k = `${a.item_type}:${a.id}`;
        return {
          id: a.id,
          item_type: a.item_type,
          title: carryEdits[k]?.title || a.title,
          duration_minutes: carryEdits[k]?.duration_minutes || a.estimated_minutes || 45,
          remaining_work: remainingMap[k] || "",
        };
      });
    await apiFetch("/briefings/evening/submit", {
      method: "POST",
      body: JSON.stringify({
        review_date: evening.review_date,
        accomplishments,
        difficulties,
        improvements,
        carry_forward_notes: carryNotes,
        activity_statuses,
        checkpoint_answers: checkpoints,
        carry_forward_selections,
      }),
    });
    setFeedback("Evening review saved permanently to Work History. Follow-up reminders stopped.");
    await loadData();
    onRefresh();
  };

  const handleProposeSchedule = async () => {
    if (!evening) return;
    const selectedItems = evening.activities
      .filter((a) => carrySelected[`${a.item_type}:${a.id}`])
      .map((a) => {
        const k = `${a.item_type}:${a.id}`;
        return {
          id: a.id,
          item_type: a.item_type,
          title: carryEdits[k]?.title || a.title,
          duration_minutes: carryEdits[k]?.duration_minutes || a.estimated_minutes || 45,
          priority: a.priority || "medium",
          remaining_work: remainingMap[k] || "",
        };
      });
    if (selectedItems.length === 0) {
      setFeedback("Select at least one pending task to generate tomorrow's schedule.");
      return;
    }
    const res = await apiFetch<NonNullable<typeof proposedSchedule>>("/briefings/evening/propose-schedule", {
      method: "POST",
      body: JSON.stringify({ items: selectedItems }),
    });
    setProposedSchedule(res);
  };

  const handleApproveSchedule = async () => {
    if (!proposedSchedule || !evening) return;
    await apiFetch("/briefings/evening/approve-schedule", {
      method: "POST",
      body: JSON.stringify({
        target_date: proposedSchedule.target_date,
        review_date: evening.review_date,
        slots: proposedSchedule.proposed_slots.map((s) => ({
          id: s.id,
          item_type: s.item_type,
          title: s.title,
          start_time: s.start_time,
          duration_minutes: s.duration_minutes,
          remaining_work: s.remaining_work,
        })),
      }),
    });
    setFeedback(`Approved and scheduled ${proposedSchedule.proposed_slots.length} item(s) for ${proposedSchedule.target_date}.`);
    setProposedSchedule(null);
    setCarrySelected({});
    await loadData();
    onRefresh();
  };

  const applyNextDayAction = async (itemId: string, itemType: string, action: string) => {
    await apiFetch("/briefings/evening/next-day-action", {
      method: "POST",
      body: JSON.stringify({ item_id: itemId, item_type: itemType, action }),
    });
    await loadData();
    onRefresh();
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex gap-2">
          <button
            onClick={() => setTab("morning")}
            className={`px-4 py-2 rounded-xl text-xs font-medium flex items-center gap-2 ${
              tab === "morning" ? "bg-indigo-600 text-white" : "card-surface text-muted"
            }`}
          >
            <Sun className="w-4 h-4 text-amber-400" /> Morning Personal Assistant
          </button>
          <button
            onClick={() => setTab("evening")}
            className={`px-4 py-2 rounded-xl text-xs font-medium flex items-center gap-2 ${
              tab === "evening" ? "bg-indigo-600 text-white" : "card-surface text-muted"
            }`}
          >
            <Moon className="w-4 h-4 text-cyan-400" /> Nightly Review & Next-Day Plan
          </button>
        </div>
        {feedback && <span className="text-xs text-emerald-400">{feedback}</span>}
      </div>

      {tab === "morning" && morning && (
        <div className="space-y-4">
          <div className="card-surface p-6 bg-gradient-to-br from-amber-500/10 via-[var(--bg-card)] to-indigo-500/10 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p className="text-xs text-amber-500 uppercase tracking-wider">{morning.date_label}</p>
                <h2 className="text-xl font-bold mt-1">{morning.greeting}</h2>
              </div>
              <div className="flex flex-wrap gap-2">
                {morning.morning_acknowledged ? (
                  <span className="px-3 py-2 rounded-xl bg-emerald-500/15 text-emerald-500 text-xs font-medium flex items-center gap-1">
                    <Check className="w-3.5 h-3.5" /> Acknowledged Today
                  </span>
                ) : (
                  <button
                    onClick={handleAcknowledgeMorning}
                    className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs flex items-center gap-1.5"
                  >
                    <Check className="w-3.5 h-3.5" /> Mark as Acknowledged
                  </button>
                )}
                <button
                  onClick={dispatchBriefingNotification}
                  className="px-3.5 py-2 rounded-xl bg-amber-600/20 border border-amber-500/40 text-amber-500 text-xs flex items-center gap-1.5"
                >
                  <Send className="w-3.5 h-3.5" /> Send Briefing Notification
                </button>
                <button
                  onClick={handleOpenSchedule}
                  className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs flex items-center gap-1.5"
                >
                  Open Complete Schedule <ArrowRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>

            <pre className="p-4 rounded-xl surface-sub text-sm whitespace-pre-wrap font-sans leading-relaxed">
              {morning.briefing_text}
            </pre>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div className="p-4 rounded-xl surface-sub">
                <h3 className="text-xs font-semibold uppercase text-muted mb-2">Carried Forward</h3>
                {morning.carried_forward.length === 0 ? (
                  <p className="text-xs text-muted">All previous tasks are up to date.</p>
                ) : (
                  morning.carried_forward.map((c) => (
                    <p key={c.id} className="text-xs py-1">• {c.title}</p>
                  ))
                )}
              </div>
              <div className="p-4 rounded-xl surface-sub">
                <h3 className="text-xs font-semibold uppercase text-muted mb-2">Today&apos;s Habits</h3>
                {morning.habit_activities.length === 0 ? (
                  <p className="text-xs text-muted">No habits scheduled today.</p>
                ) : (
                  morning.habit_activities.map((h) => (
                    <p key={h.id} className="text-xs py-1">• {h.title} ({h.streak}d streak)</p>
                  ))
                )}
              </div>
            </div>
          </div>

          {/* Module 3: Morning Daily Intention (Optional, Independent) */}
          <div className="card-surface p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-semibold text-base">Morning Daily Intention</h3>
                <p className="text-xs text-muted">What do you want to accomplish today? (Optional — saves for today and connects to Nightly Review)</p>
              </div>
              {intentionData?.intention?.status && (
                <span className="px-2.5 py-1 rounded-full text-[11px] bg-indigo-500/15 text-indigo-500 capitalize">
                  Status: {intentionData.intention.status}
                </span>
              )}
            </div>

            {intentionData && intentionData.study_suggestions.length > 0 && (
              <div className="p-3 rounded-xl surface-sub text-xs space-y-1">
                <p className="font-semibold text-muted">Today&apos;s Scheduled Study Suggestions:</p>
                <div className="flex flex-wrap gap-1.5">
                  {intentionData.study_suggestions.map((s) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => setIntentionText((prev) => (prev ? `${prev}\n- ${s.title}` : `- ${s.title}`))}
                      className="px-2.5 py-1 rounded-lg btn-secondary text-[11px]"
                    >
                      + {s.title} ({s.minutes}m)
                    </button>
                  ))}
                </div>
              </div>
            )}

            <textarea
              rows={4}
              value={intentionText}
              onChange={(e) => setIntentionText(e.target.value)}
              placeholder={"- Complete React lesson 5\n- Finish college assignment\n- Practice JavaScript"}
              className="w-full px-3 py-2.5 rounded-xl text-sm"
            />

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={async () => {
                  if (!intentionText.trim()) return;
                  await apiFetch("/intentions/today", {
                    method: "POST",
                    body: JSON.stringify({ raw_text: intentionText }),
                  });
                  setFeedback("Today's intention saved. Daily intention follow-ups stopped for today.");
                  await loadData();
                  onRefresh();
                }}
                className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium"
              >
                Save Today&apos;s Intention
              </button>
              <button
                type="button"
                onClick={async () => {
                  if (!intentionText.trim()) return;
                  const res = await apiFetch<{ suggestions: NonNullable<typeof intentionSuggestions> }>("/intentions/today/convert-to-tasks", {
                    method: "POST",
                    body: JSON.stringify({ raw_text: intentionText }),
                  });
                  setIntentionSuggestions(res.suggestions.map((s) => ({ ...s, selected: !s.already_exists })));
                }}
                className="px-4 py-2 rounded-xl btn-secondary text-xs font-medium flex items-center gap-1.5"
              >
                <Sparkles className="w-3.5 h-3.5 text-indigo-400" /> Convert to Tasks
              </button>
              <button
                type="button"
                onClick={async () => {
                  await apiFetch("/intentions/today/skip", { method: "POST" });
                  setFeedback("Skipped today's intention.");
                  await loadData();
                }}
                className="px-4 py-2 rounded-xl btn-secondary text-xs text-muted"
              >
                Skip for Today
              </button>
            </div>

            {intentionSuggestions && (
              <div className="p-4 rounded-xl surface-sub border-indigo-500/40 space-y-3 text-xs">
                <div className="flex justify-between items-center">
                  <strong>Approve Converted Tasks (Duplicate Check Active)</strong>
                  <button onClick={() => setIntentionSuggestions(null)} className="text-muted">Close</button>
                </div>
                {intentionSuggestions.map((sg, idx) => (
                  <div key={idx} className="flex flex-wrap items-center gap-2">
                    <input
                      type="checkbox"
                      checked={!!sg.selected}
                      onChange={(e) => {
                        const copy = [...intentionSuggestions];
                        copy[idx] = { ...sg, selected: e.target.checked };
                        setIntentionSuggestions(copy);
                      }}
                    />
                    <input
                      type="text"
                      value={sg.title}
                      onChange={(e) => {
                        const copy = [...intentionSuggestions];
                        copy[idx] = { ...sg, title: e.target.value };
                        setIntentionSuggestions(copy);
                      }}
                      className="flex-1 min-w-[180px] px-2.5 py-1 rounded-lg text-xs"
                    />
                    {sg.already_exists && <span className="text-amber-500 text-[11px]">Duplicate</span>}
                  </div>
                ))}
                <button
                  type="button"
                  onClick={async () => {
                    const chosen = intentionSuggestions.filter((s) => s.selected);
                    const r = await apiFetch<{ created_count: number }>("/intentions/today/approve-tasks", {
                      method: "POST",
                      body: JSON.stringify({ tasks: chosen }),
                    });
                    setIntentionSuggestions(null);
                    setFeedback(`Created ${r.created_count} approved task(s).`);
                    onRefresh();
                  }}
                  className="px-4 py-1.5 rounded-lg bg-emerald-600 text-white text-xs font-medium"
                >
                  Approve &amp; Add Selected Tasks
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "evening" && evening && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="card-surface p-4">
              <p className="text-xs text-muted">Completion Rate</p>
              <p className="text-2xl font-bold mt-1">{evening.completion_percentage}%</p>
            </div>
            <div className="card-surface p-4">
              <p className="text-xs text-muted">Completed / Planned</p>
              <p className="text-2xl font-bold mt-1">{evening.completed_count} / {evening.total_planned}</p>
            </div>
            <div className="card-surface p-4">
              <p className="text-xs text-muted">Study & Focus Time</p>
              <p className="text-2xl font-bold mt-1">{evening.total_study_minutes}m</p>
            </div>
            <div className="card-surface p-4">
              <p className="text-xs text-muted">Habits Completed</p>
              <p className="text-2xl font-bold mt-1">{evening.habits_completed_count}</p>
            </div>
          </div>

          <form onSubmit={submitEveningReview} className="card-surface p-6 space-y-4">
            <h3 className="font-semibold text-sm">Today&apos;s Completion Checklist ({evening.review_date})</h3>
            <div className="space-y-2">
              {evening.activities.length === 0 ? (
                <p className="text-xs text-muted">No tasks or study topics scheduled for today.</p>
              ) : (
                evening.activities.map((act) => {
                  const k = `${act.item_type}:${act.id}`;
                  return (
                    <div key={k} className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl surface-sub">
                      <span className="text-sm">{act.title}</span>
                      <select
                        value={statusMap[k] || act.review_status}
                        onChange={(e) => setStatusMap({ ...statusMap, [k]: e.target.value })}
                        className="px-2.5 py-1 rounded-lg btn-secondary text-xs"
                      >
                        <option value="completed">Completed</option>
                        <option value="partially_completed">Partially Completed</option>
                        <option value="not_completed">Not Completed</option>
                        <option value="postponed">Postponed</option>
                      </select>
                    </div>
                  );
                })
              )}
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-2">
              <div>
                <label className="block text-xs text-muted mb-1">1. What did you accomplish today?</label>
                <textarea rows={2} value={accomplishments} onChange={(e) => setAccomplishments(e.target.value)} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
              </div>
              <div>
                <label className="block text-xs text-muted mb-1">2. What difficulties did you face?</label>
                <textarea rows={2} value={difficulties} onChange={(e) => setDifficulties(e.target.value)} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
              </div>
              <div>
                <label className="block text-xs text-muted mb-1">3. What should you improve tomorrow?</label>
                <textarea rows={2} value={improvements} onChange={(e) => setImprovements(e.target.value)} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
              </div>
              <div>
                <label className="block text-xs text-muted mb-1">4. What should be carried forward?</label>
                <textarea rows={2} value={carryNotes} onChange={(e) => setCarryNotes(e.target.value)} className="w-full px-3 py-2 rounded-xl surface-sub text-xs" />
              </div>
            </div>

            {/* Section: Today's Task Completion Status (Yes / Partially / No) */}
            <div className="pt-4 border-t border-theme space-y-3">
              <h4 className="font-semibold text-sm">Today&apos;s Task Completion Status</h4>
              {evening.activities.length === 0 ? (
                <p className="text-xs text-muted">No tasks or study topics scheduled for today.</p>
              ) : (
                <div className="space-y-2">
                  {evening.activities.map((act) => {
                    const k = `${act.item_type}:${act.id}`;
                    const curStatus = statusMap[k] || act.review_status;
                    return (
                      <div key={k} className="p-3 rounded-xl surface-sub space-y-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-medium">{act.title}</span>
                          <div className="flex gap-1.5">
                            {[
                              { val: "completed", label: "Yes", cls: "bg-emerald-600 text-white" },
                              { val: "partially_completed", label: "Partially", cls: "bg-amber-600 text-white" },
                              { val: "not_completed", label: "No", cls: "bg-rose-600 text-white" },
                            ].map((opt) => (
                              <button
                                key={opt.val}
                                type="button"
                                onClick={() => setStatusMap({ ...statusMap, [k]: opt.val })}
                                className={`px-3 py-1 rounded-lg text-xs font-medium transition ${
                                  curStatus === opt.val ? opt.cls : "btn-secondary"
                                }`}
                              >
                                {opt.label}
                              </button>
                            ))}
                          </div>
                        </div>
                        {curStatus === "partially_completed" && (
                          <input
                            type="text"
                            value={remainingMap[k] || ""}
                            onChange={(e) => setRemainingMap({ ...remainingMap, [k]: e.target.value })}
                            placeholder="Enter remaining work to preserve completed portion..."
                            className="w-full px-3 py-1.5 rounded-lg text-xs"
                          />
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Section: Four Completion Checkpoint Questions */}
            <div className="pt-4 border-t border-theme space-y-3">
              <h4 className="font-semibold text-sm">Completion Checkpoint Questions</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {[
                  { key: "high_priority", q: "1. Did you complete all your high-priority tasks today?" },
                  { key: "planned_study", q: "2. Did you complete your planned study activities?" },
                  { key: "personal_goals", q: "3. Did you complete your personal tasks and daily goals?" },
                  { key: "planned_work", q: "4. Did you finish the work you originally planned for today?" },
                ].map((cp) => (
                  <div key={cp.key} className="p-3 rounded-xl surface-sub space-y-2">
                    <p className="text-xs font-medium">{cp.q}</p>
                    <div className="flex gap-1.5">
                      {["yes", "partially", "no"].map((ans) => (
                        <button
                          key={ans}
                          type="button"
                          onClick={() => setCheckpoints({ ...checkpoints, [cp.key]: ans })}
                          className={`px-2.5 py-1 rounded-lg text-xs capitalize ${
                            checkpoints[cp.key] === ans ? "bg-indigo-600 text-white" : "btn-secondary"
                          }`}
                        >
                          {ans}
                        </button>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <button type="submit" className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4" /> Save Evening Review to Work History
            </button>
          </form>

          {/* Section: Optional Carry-Forward to Tomorrow */}
          <div className="card-surface p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="font-semibold text-sm">Move Pending Work to Tomorrow (Optional)</h3>
                <p className="text-xs text-muted">Select only the Partially or No tasks you want carried forward.</p>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    const nextSel: Record<string, boolean> = {};
                    evening.activities.forEach((a) => {
                      const k = `${a.item_type}:${a.id}`;
                      const st = statusMap[k] || a.review_status;
                      if (st === "partially_completed" || st === "not_completed") nextSel[k] = true;
                    });
                    setCarrySelected(nextSel);
                  }}
                  className="px-3 py-1.5 rounded-lg btn-secondary text-xs"
                >
                  Select All Pending
                </button>
                <button
                  type="button"
                  onClick={handleProposeSchedule}
                  className="px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5"
                >
                  <Sparkles className="w-3.5 h-3.5" /> Generate Tomorrow&apos;s Schedule
                </button>
              </div>
            </div>

            <div className="space-y-2">
              {evening.activities
                .filter((a) => {
                  const st = statusMap[`${a.item_type}:${a.id}`] || a.review_status;
                  return st === "partially_completed" || st === "not_completed";
                })
                .map((a) => {
                  const k = `${a.item_type}:${a.id}`;
                  const checked = !!carrySelected[k];
                  return (
                    <div key={k} className="p-3 rounded-xl surface-sub flex flex-wrap items-center gap-3">
                      <label className="flex items-center gap-2 text-xs font-medium cursor-pointer">
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={(e) => setCarrySelected({ ...carrySelected, [k]: e.target.checked })}
                        />
                        Add to Tomorrow
                      </label>
                      <input
                        type="text"
                        value={carryEdits[k]?.title ?? a.title}
                        onChange={(e) =>
                          setCarryEdits({
                            ...carryEdits,
                            [k]: { title: e.target.value, duration_minutes: carryEdits[k]?.duration_minutes || 45 },
                          })
                        }
                        className="flex-1 min-w-[180px] px-2.5 py-1.5 rounded-lg text-xs"
                      />
                      <div className="flex items-center gap-1 text-xs">
                        <input
                          type="number"
                          min={5}
                          max={480}
                          value={carryEdits[k]?.duration_minutes || 45}
                          onChange={(e) =>
                            setCarryEdits({
                              ...carryEdits,
                              [k]: { title: carryEdits[k]?.title ?? a.title, duration_minutes: Number(e.target.value) || 45 },
                            })
                          }
                          className="w-16 px-2 py-1.5 rounded-lg text-xs"
                        />
                        <span className="text-muted">min</span>
                      </div>
                    </div>
                  );
                })}
            </div>
          </div>

          {/* Section: Tomorrow's Proposed Schedule */}
          {proposedSchedule && (
            <div className="card-surface p-6 space-y-4 border-indigo-500/40">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="font-semibold text-sm">
                  Proposed Schedule for {proposedSchedule.target_date}
                </h3>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() => setProposedSchedule(null)}
                    className="px-3 py-1.5 rounded-lg btn-secondary text-xs"
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    onClick={handleApproveSchedule}
                    className="px-4 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-medium"
                  >
                    Approve &amp; Save Schedule
                  </button>
                </div>
              </div>

              {proposedSchedule.warnings.length > 0 && (
                <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/40 space-y-1 text-xs text-amber-500">
                  {proposedSchedule.warnings.map((w, idx) => (
                    <p key={idx} className="flex items-center gap-1.5">
                      <AlertTriangle className="w-4 h-4 shrink-0" /> {w}
                    </p>
                  ))}
                </div>
              )}

              {proposedSchedule.existing_events.length > 0 && (
                <div className="space-y-1">
                  <p className="text-[11px] uppercase text-muted font-semibold">Existing Tomorrow Commitments</p>
                  {proposedSchedule.existing_events.map((ev, i) => (
                    <div key={i} className="px-3 py-2 rounded-lg surface-sub text-xs flex justify-between">
                      <span>{ev.title} ({ev.source})</span>
                      <span className="font-mono text-muted">{ev.start_time} – {ev.end_time}</span>
                    </div>
                  ))}
                </div>
              )}

              <div className="space-y-2">
                <p className="text-[11px] uppercase text-muted font-semibold">Proposed Carry-Forward Slots (Editable)</p>
                {proposedSchedule.proposed_slots.map((slot, idx) => (
                  <div key={slot.id} className="p-3 rounded-xl surface-sub flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-medium">{slot.title} ({slot.duration_minutes}m)</span>
                    <input
                      type="time"
                      value={slot.start_time}
                      onChange={(e) => {
                        const updated = [...proposedSchedule.proposed_slots];
                        updated[idx] = { ...slot, start_time: e.target.value };
                        setProposedSchedule({ ...proposedSchedule, proposed_slots: updated });
                      }}
                      className="px-2.5 py-1 rounded-lg text-xs"
                    />
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Section: Morning Intention – End-of-Day Result */}
          {intentionData?.intention && intentionData.intention.goals.length > 0 && (
            <div className="card-surface p-6 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="font-semibold text-sm">Morning Intention – End-of-Day Result</h3>
                  <p className="text-xs text-muted">
                    Original Morning Goals • Completion: {intentionData.intention.completion_percentage}%
                  </p>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    const selectedIds = Object.keys(intentionCarryIds).filter((id) => intentionCarryIds[id]);
                    if (selectedIds.length === 0) return;
                    const res = await apiFetch<{ carried_forward_count: number }>("/intentions/today/carry-forward", {
                      method: "POST",
                      body: JSON.stringify({ goal_ids: selectedIds }),
                    });
                    setFeedback(`Carried forward ${res.carried_forward_count} intention goal(s) to tomorrow.`);
                    setIntentionCarryIds({});
                    await loadData();
                    onRefresh();
                  }}
                  className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs"
                >
                  Carry Forward Selected Intentions
                </button>
              </div>
              <div className="space-y-2">
                {intentionData.intention.goals.map((g) => (
                  <div key={g.id} className="p-3 rounded-xl surface-sub flex flex-wrap items-center justify-between gap-2 text-xs">
                    <span className="font-medium">{g.title}</span>
                    <div className="flex flex-wrap items-center gap-2">
                      {(["yes", "partially", "no"] as const).map((st) => (
                        <button
                          key={st}
                          type="button"
                          onClick={async () => {
                            await apiFetch("/intentions/today/review", {
                              method: "POST",
                              body: JSON.stringify({ items: [{ id: g.id, status: st }] }),
                            });
                            await loadData();
                          }}
                          className={`px-2.5 py-1 rounded-lg capitalize ${
                            g.status === st ? "bg-indigo-600 text-white" : "btn-secondary"
                          }`}
                        >
                          {st}
                        </button>
                      ))}
                      {(g.status === "partially" || g.status === "no") && !g.carried_forward && (
                        <label className="flex items-center gap-1.5 ml-2">
                          <input
                            type="checkbox"
                            checked={!!intentionCarryIds[g.id]}
                            onChange={(e) => setIntentionCarryIds({ ...intentionCarryIds, [g.id]: e.target.checked })}
                          />
                          Carry forward to tomorrow
                        </label>
                      )}
                      {g.carried_forward && <span className="text-emerald-500">Carried forward</span>}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Safe Next-Day Suggestions (User approval required) */}
          <div className="card-surface p-6 space-y-3">
            <h3 className="font-semibold text-sm">Unfinished Tasks – Choose Action for Tomorrow</h3>
            <p className="text-xs text-muted">Tasks are never moved automatically without your approval.</p>
            {evening.unfinished_suggestions.length === 0 ? (
              <p className="text-xs text-emerald-400">Nothing left unfinished today!</p>
            ) : (
              evening.unfinished_suggestions.map((u) => (
                <div key={`${u.item_type}-${u.id}`} className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-xl surface-sub">
                  <span className="text-sm">{u.title}</span>
                  <div className="flex flex-wrap gap-1.5">
                    <button onClick={() => applyNextDayAction(u.id, u.item_type, "carry_forward")} className="px-2.5 py-1 rounded-lg bg-indigo-600/20 text-indigo-300 text-xs flex items-center gap-1">
                      <Calendar className="w-3 h-3" /> Carry Forward
                    </button>
                    <button onClick={() => applyNextDayAction(u.id, u.item_type, "break_down")} className="px-2.5 py-1 rounded-lg bg-cyan-600/20 text-cyan-300 text-xs flex items-center gap-1">
                      <GitBranch className="w-3 h-3" /> Break Into Smaller
                    </button>
                    <button onClick={() => applyNextDayAction(u.id, u.item_type, "skip")} className="px-2.5 py-1 rounded-lg btn-secondary text-muted text-xs flex items-center gap-1">
                      <SkipForward className="w-3 h-3" /> Skip
                    </button>
                    <button onClick={() => applyNextDayAction(u.id, u.item_type, "delete")} className="px-2.5 py-1 rounded-lg bg-rose-600/20 text-rose-300 text-xs flex items-center gap-1">
                      <Trash2 className="w-3 h-3" /> Delete
                    </button>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
