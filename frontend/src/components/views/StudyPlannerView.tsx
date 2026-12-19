"use client";

import React, { useState } from "react";
import {
  BookOpen,
  Upload,
  Sparkles,
  Download,
  CalendarPlus,
  RefreshCw,
  CheckCircle2,
  Flame,
  Edit3,
  FileText,
} from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "@/lib/api";
import { BulkActionBar, DeleteButton, EditButton, PendingDeleteTarget } from "@/components/DeleteSystem";
import type { StudyPlan, StudyTopic } from "@/lib/types";

interface StudyPlannerViewProps {
  plans: StudyPlan[];
  onRefresh: () => void;
  onRequestDelete: (target: PendingDeleteTarget) => void;
}

const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function StudyPlannerView({ plans, onRefresh, onRequestDelete }: StudyPlannerViewProps) {
  const [selectedPlanId, setSelectedPlanId] = useState<string>(plans[0]?.id || "");
  const [viewTab, setViewTab] = useState<"weekly" | "daily" | "subjects" | "resources" | "source">("weekly");
  const [selectedTopics, setSelectedTopics] = useState<Record<string, boolean>>({});
  const [todayResources, setTodayResources] = useState<{
    date: string;
    topics: Array<{
      topic_id: string;
      topic_title: string;
      scheduled_date: string;
      resources: Array<{
        id: string;
        title: string;
        url: string;
        platform_name: string;
        resource_type: string;
        pricing_tier: string;
        is_verified: boolean;
        verification_note: string;
        estimated_minutes: number;
        learning_objective: string;
        recommended_practice: string;
        suggested_assignment: string;
        expected_outcome: string;
        suggested_tasks: Array<{ title: string; estimated_minutes: number; priority: string }>;
        is_completed: boolean;
        is_saved: boolean;
      }>;
    }>;
  } | null>(null);
  const [resourceMsg, setResourceMsg] = useState("");
  const [selectedResourceTasks, setSelectedResourceTasks] = useState<Record<string, boolean>>({});

  const loadResources = async (planId: string) => {
    if (!planId) return;
    const res = await apiFetch<NonNullable<typeof todayResources>>(`/study/resources/today?plan_id=${planId}`);
    setTodayResources(res);
  };

  React.useEffect(() => {
    if (plans[0]?.id) {
      loadResources(selectedPlanId || plans[0].id).catch(() => undefined);
    }
  }, [selectedPlanId, plans.length]);

  // Creation form
  const [title, setTitle] = useState("");
  const [rawContent, setRawContent] = useState("");
  const [startDate, setStartDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [targetDate, setTargetDate] = useState("");
  const [hoursPerDay, setHoursPerDay] = useState(3);
  const [studyDays, setStudyDays] = useState<number[]>([0, 1, 2, 3, 4, 5, 6]);
  const [revisionDays, setRevisionDays] = useState<number[]>([6]);
  const [preferredTime, setPreferredTime] = useState("08:00");
  const [breakMins, setBreakMins] = useState(10);
  const [dailyLimit, setDailyLimit] = useState(5);
  const [prioritySubjects, setPrioritySubjects] = useState("");
  const [examLabel, setExamLabel] = useState("");
  const [examDate, setExamDate] = useState("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [processing, setProcessing] = useState(false);
  const [editingTopic, setEditingTopic] = useState<StudyTopic | null>(null);

  const activePlan = plans.find((p) => p.id === selectedPlanId) || plans[0] || null;
  const allTopics = activePlan ? activePlan.subjects.flatMap((s) => s.topics) : [];
  const completedCount = allTopics.filter((t) => t.is_completed).length;
  const pct = allTopics.length ? Math.round((completedCount / allTopics.length) * 100) : 0;

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setProcessing(true);
    try {
      let created: StudyPlan;
      if (uploadFile) {
        const fd = new FormData();
        fd.append("title", title.trim() || uploadFile.name);
        fd.append("start_date", startDate);
        fd.append("available_hours_per_day", String(hoursPerDay));
        fd.append("daily_task_limit", String(dailyLimit));
        fd.append("study_days_json", JSON.stringify(studyDays));
        fd.append("weekly_revision_days_json", JSON.stringify(revisionDays));
        fd.append("file", uploadFile);
        const { access } = getTokens();
        const res = await fetch(`${getApiBase()}/study/plans/upload`, {
          method: "POST",
          headers: access ? { Authorization: `Bearer ${access}` } : {},
          body: fd,
        });
        if (!res.ok) throw new Error("Upload failed");
        created = await res.json();
      } else {
        created = await apiFetch<StudyPlan>("/study/plans", {
          method: "POST",
          body: JSON.stringify({
            title: title.trim(),
            raw_content: rawContent,
            start_date: startDate,
            target_completion_date: targetDate || null,
            available_hours_per_day: hoursPerDay,
            study_days: studyDays,
            preferred_study_times: [preferredTime],
            break_duration_minutes: breakMins,
            weekly_revision_days: revisionDays,
            exam_dates: examLabel && examDate ? [{ subject: examLabel, date: examDate }] : [],
            priority_subjects: prioritySubjects
              .split(",")
              .map((s) => s.trim())
              .filter(Boolean),
            daily_task_limit: dailyLimit,
          }),
        });
      }
      setSelectedPlanId(created.id);
      setTitle("");
      setRawContent("");
      setUploadFile(null);
      onRefresh();
    } finally {
      setProcessing(false);
    }
  };

  const toggleTopicComplete = async (topic: StudyTopic) => {
    await apiFetch(`/study/topics/${topic.id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_completed: !topic.is_completed }),
    });
    onRefresh();
  };

  const saveTopicEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingTopic) return;
    await apiFetch(`/study/topics/${editingTopic.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        title: editingTopic.title,
        chapter: editingTopic.chapter,
        estimated_minutes: editingTopic.estimated_minutes,
        scheduled_date: editingTopic.scheduled_date,
        scheduled_start_time: editingTopic.scheduled_start_time,
        notes: editingTopic.notes,
      }),
    });
    setEditingTopic(null);
    onRefresh();
  };

  const rescheduleIncomplete = async () => {
    if (!activePlan) return;
    await apiFetch(`/study/plans/${activePlan.id}/reschedule`, {
      method: "POST",
      body: JSON.stringify({ start_date: new Date().toISOString().slice(0, 10), preserve_completed: true }),
    });
    onRefresh();
  };

  const downloadExport = async (ext: "pdf" | "ics") => {
    if (!activePlan) return;
    const { access } = getTokens();
    const res = await fetch(`${getApiBase()}/study/plans/${activePlan.id}/export/${ext}`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${activePlan.title}.${ext}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  // Group topics by week
  const weeksMap = new Map<number, StudyTopic[]>();
  for (const t of allTopics) {
    const arr = weeksMap.get(t.week_number) || [];
    arr.push(t);
    weeksMap.set(t.week_number, arr);
  }

  return (
    <div className="space-y-6">
      {/* AI Study Breakdown Form */}
      <div className="card-surface p-6 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <div className="flex items-center gap-2">
            <Sparkles className="w-5 h-5 text-indigo-400" />
            <h2 className="font-semibold text-base">AI Study Breakdown Engine (Supports 5,000+ Lines & PDF/DOCX/CSV/MD)</h2>
          </div>
          <span className="text-xs text-muted">Token-aware chunked processing • Original document preserved</span>
        </div>

        <form onSubmit={handleGenerate} className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <input
              type="text"
              required={!uploadFile}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Study Plan Title (e.g. Full-Stack Python & ML Mastery)"
              className="px-3 py-2.5 rounded-xl surface-sub text-sm"
            />
            <label className="flex items-center justify-between px-3 py-2 rounded-xl surface-sub border border-dashed border-indigo-500/50 text-xs cursor-pointer hover:btn-secondary">
              <span className="flex items-center gap-2 truncate">
                <Upload className="w-4 h-4 text-indigo-400 shrink-0" />
                {uploadFile ? uploadFile.name : "Upload PDF, DOCX, TXT, CSV, or MD"}
              </span>
              <input
                type="file"
                accept=".pdf,.docx,.txt,.csv,.md,.markdown"
                className="hidden"
                onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
              />
            </label>
          </div>

          {!uploadFile && (
            <textarea
              rows={6}
              required
              value={rawContent}
              onChange={(e) => setRawContent(e.target.value)}
              placeholder={"Paste complete syllabus, notes, or 5,000+ line study curriculum here...\nExample:\nLearn Python:\n- Variables\n- Data types\n- Loops\n- Functions\n- OOP\n- Projects"}
              className="w-full px-3 py-2.5 rounded-xl surface-sub text-sm font-mono"
            />
          )}

          {/* Schedule Configuration */}
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Start Date</label>
              <input type="date" value={startDate} onChange={(e) => setStartDate(e.target.value)} className="w-full px-2.5 py-2 rounded-lg surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Target Date</label>
              <input type="date" value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="w-full px-2.5 py-2 rounded-lg surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Hours / Day</label>
              <input type="number" step="0.5" min="0.5" max="16" value={hoursPerDay} onChange={(e) => setHoursPerDay(Number(e.target.value))} className="w-full px-2.5 py-2 rounded-lg surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Preferred Time</label>
              <input type="time" value={preferredTime} onChange={(e) => setPreferredTime(e.target.value)} className="w-full px-2.5 py-2 rounded-lg surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Break (min)</label>
              <input type="number" min="0" max="60" value={breakMins} onChange={(e) => setBreakMins(Number(e.target.value))} className="w-full px-2.5 py-2 rounded-lg surface-sub text-xs" />
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Daily Task Limit</label>
              <input type="number" min="1" max="25" value={dailyLimit} onChange={(e) => setDailyLimit(Number(e.target.value))} className="w-full px-2.5 py-2 rounded-lg surface-sub text-xs" />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div>
              <label className="block text-[11px] text-muted mb-1">Study Days</label>
              <div className="flex flex-wrap gap-1">
                {DAY_NAMES.map((d, idx) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() =>
                      setStudyDays((prev) => (prev.includes(idx) ? prev.filter((x) => x !== idx) : [...prev, idx]))
                    }
                    className={`px-2 py-1 rounded text-[11px] ${
                      studyDays.includes(idx) ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
                    }`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>
            <div>
              <label className="block text-[11px] text-muted mb-1">Weekly Revision Days</label>
              <div className="flex flex-wrap gap-1">
                {DAY_NAMES.map((d, idx) => (
                  <button
                    key={d}
                    type="button"
                    onClick={() =>
                      setRevisionDays((prev) => (prev.includes(idx) ? prev.filter((x) => x !== idx) : [...prev, idx]))
                    }
                    className={`px-2 py-1 rounded text-[11px] ${
                      revisionDays.includes(idx) ? "bg-emerald-600 text-white" : "btn-secondary text-muted"
                    }`}
                  >
                    {d}
                  </button>
                ))}
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] text-muted mb-1">Priority Subjects</label>
                <input
                  type="text"
                  value={prioritySubjects}
                  onChange={(e) => setPrioritySubjects(e.target.value)}
                  placeholder="Python, Algorithms"
                  className="w-full px-2.5 py-1.5 rounded-lg surface-sub text-xs"
                />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Exam Date</label>
                <div className="flex gap-1">
                  <input
                    type="text"
                    value={examLabel}
                    onChange={(e) => setExamLabel(e.target.value)}
                    placeholder="Exam"
                    className="w-1/2 px-2 py-1.5 rounded-lg surface-sub text-xs"
                  />
                  <input
                    type="date"
                    value={examDate}
                    onChange={(e) => setExamDate(e.target.value)}
                    className="w-1/2 px-1 py-1.5 rounded-lg surface-sub text-xs"
                  />
                </div>
              </div>
            </div>
          </div>

          <button
            type="submit"
            disabled={processing}
            className="px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-2"
          >
            <Sparkles className="w-4 h-4" />
            {processing ? "Analyzing Chunks & Generating Schedule..." : "Generate Actionable Study Schedule"}
          </button>
        </form>
      </div>

      {/* Active Plans Selector & Schedule Viewer */}
      {plans.length > 0 && activePlan && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-2">
              {plans.map((p) => (
                <div
                  key={p.id}
                  onClick={() => setSelectedPlanId(p.id)}
                  className={`px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-2 cursor-pointer border ${
                    activePlan.id === p.id ? "bg-indigo-600 text-white border-indigo-500" : "card-surface"
                  }`}
                >
                  <BookOpen className="w-3.5 h-3.5 shrink-0" />
                  <span className="truncate max-w-[180px]">{p.title}</span>
                  <DeleteButton
                    compact
                    title={`Delete study plan "${p.title}"`}
                    onClick={() =>
                      onRequestDelete({
                        id: p.id,
                        item_type: "study_plan",
                        name: p.title,
                      })
                    }
                  />
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-2">
              <button onClick={rescheduleIncomplete} className="px-3 py-1.5 rounded-lg btn-secondary  text-xs flex items-center gap-1.5">
                <RefreshCw className="w-3.5 h-3.5" /> Reschedule Incomplete
              </button>
              <button onClick={() => downloadExport("pdf")} className="px-3 py-1.5 rounded-lg btn-secondary  text-xs flex items-center gap-1.5">
                <Download className="w-3.5 h-3.5" /> PDF
              </button>
              <button onClick={() => downloadExport("ics")} className="px-3 py-1.5 rounded-lg btn-secondary  text-xs flex items-center gap-1.5">
                <CalendarPlus className="w-3.5 h-3.5" /> Export .ICS
              </button>
            </div>
          </div>

          {/* Progress Summary */}
          <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-4">
            <div className="space-y-1 flex-1 min-w-[200px]">
              <div className="flex items-center gap-2 flex-wrap">
                <h3 className="font-semibold text-sm">{activePlan.title}</h3>
                <DeleteButton
                  compact
                  title={`Delete study plan "${activePlan.title}"`}
                  onClick={() =>
                    onRequestDelete({
                      id: activePlan.id,
                      item_type: "study_plan",
                      name: activePlan.title,
                    })
                  }
                />
              </div>
              <p className="text-xs text-muted">
                {completedCount} / {allTopics.length} topics completed ({pct}%) • Processed {activePlan.line_count} source lines across {activePlan.total_chunks} chunk(s)
              </p>
            </div>
            <div className="flex items-center gap-4">
              <span className="text-xs flex items-center gap-1 text-amber-400">
                <Flame className="w-4 h-4" /> {activePlan.streak_days}d streak
              </span>
              <div className="w-40 h-2.5 rounded-full btn-secondary overflow-hidden">
                <div className="h-full bg-indigo-500" style={{ width: `${pct}%` }} />
              </div>
            </div>
          </div>

          {/* View Tabs */}
          <div className="flex flex-wrap gap-2">
            {(["weekly", "daily", "subjects", "resources", "source"] as const).map((tab) => (
              <button
                key={tab}
                onClick={() => {
                  setViewTab(tab);
                  if (tab === "resources" && activePlan) loadResources(activePlan.id);
                }}
                className={`px-3 py-1.5 rounded-lg text-xs capitalize ${
                  viewTab === tab ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
                }`}
              >
                {tab === "source" ? "Original Document" : tab === "resources" ? "Today's Learning Resources" : `${tab} View`}
              </button>
            ))}
          </div>

          {viewTab === "resources" && (
            <div className="space-y-4">
              <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h4 className="font-semibold text-sm">Today&apos;s Learning Resources &amp; Practice</h4>
                  <p className="text-xs text-muted">Topic-specific verified platforms, free/paid labels, and approval-gated practice tasks</p>
                </div>
                <div className="flex items-center gap-2">
                  {resourceMsg && <span className="text-xs text-emerald-500">{resourceMsg}</span>}
                  <button
                    onClick={async () => {
                      await apiFetch(`/study/plans/${activePlan.id}/research-resources?verify_live=true`, { method: "POST" });
                      await loadResources(activePlan.id);
                      setResourceMsg("Resources refreshed & URLs checked.");
                    }}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs"
                  >
                    Research &amp; Verify Links
                  </button>
                </div>
              </div>

              {!todayResources || todayResources.topics.length === 0 ? (
                <div className="card-surface p-8 text-center text-xs text-muted">
                  Click &quot;Research &amp; Verify Links&quot; to generate topic-specific resources for this study plan.
                </div>
              ) : (
                todayResources.topics.map((tp) => (
                  <div key={tp.topic_id} className="card-surface p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <h5 className="font-semibold text-sm text-indigo-500">{tp.topic_title}</h5>
                      <span className="text-xs text-muted">{tp.scheduled_date}</span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {tp.resources.map((res) => (
                        <div key={res.id} className="p-3.5 rounded-xl surface-sub space-y-2 text-xs">
                          <div className="flex items-start justify-between gap-2">
                            <div>
                              <p className="font-semibold">{res.title}</p>
                              <p className="text-[11px] text-muted">{res.platform_name} • {res.resource_type} • {res.estimated_minutes}m</p>
                            </div>
                            <span className={`px-2 py-0.5 rounded-full text-[10px] shrink-0 ${
                              res.pricing_tier.includes("Free") ? "bg-emerald-500/15 text-emerald-500" : "bg-amber-500/15 text-amber-500"
                            }`}>
                              {res.pricing_tier}
                            </span>
                          </div>
                          <p className="text-muted">{res.learning_objective}</p>
                          <p><strong>Practice:</strong> {res.recommended_practice}</p>
                          <p><strong>Assignment:</strong> {res.suggested_assignment}</p>
                          <p className="text-[11px] text-muted">{res.verification_note}</p>

                          <div className="flex flex-wrap gap-1.5 pt-1">
                            <a href={res.url} target="_blank" rel="noreferrer" className="px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-[11px]">
                              Open Resource
                            </a>
                            <button
                              onClick={async () => {
                                await apiFetch(`/study/resources/${res.id}`, {
                                  method: "PATCH",
                                  body: JSON.stringify({ is_completed: !res.is_completed }),
                                });
                                await loadResources(activePlan.id);
                              }}
                              className={`px-2.5 py-1 rounded-lg text-[11px] ${res.is_completed ? "bg-emerald-600 text-white" : "btn-secondary"}`}
                            >
                              {res.is_completed ? "Completed" : "Mark Completed"}
                            </button>
                            <button
                              onClick={async () => {
                                await apiFetch(`/study/resources/${res.id}/save-to-notes`, { method: "POST" });
                                setResourceMsg("Saved to Notepad!");
                                await loadResources(activePlan.id);
                              }}
                              className="px-2.5 py-1 rounded-lg btn-secondary text-[11px]"
                            >
                              Save to Notes
                            </button>
                            <button
                              onClick={async () => {
                                await apiFetch(`/study/resources/${res.id}/replace?verify_live=true`, { method: "POST" });
                                setResourceMsg("Replaced with an alternative verified recommendation.");
                                await loadResources(activePlan.id);
                              }}
                              className="px-2.5 py-1 rounded-lg btn-secondary text-[11px]"
                            >
                              Replace Recommendation
                            </button>
                            <button
                              onClick={async () => {
                                const newUrl = prompt("Enter replacement URL:", res.url);
                                if (!newUrl) return;
                                await apiFetch(`/study/resources/${res.id}`, {
                                  method: "PATCH",
                                  body: JSON.stringify({ url: newUrl }),
                                });
                                await loadResources(activePlan.id);
                              }}
                              className="px-2.5 py-1 rounded-lg btn-secondary text-[11px]"
                            >
                              Edit URL
                            </button>
                          </div>

                          {res.suggested_tasks && res.suggested_tasks.length > 0 && (
                            <div className="pt-2 border-t border-theme space-y-1.5">
                              <p className="font-semibold text-[11px]">Suggested Tasks (Approve to Add):</p>
                              {res.suggested_tasks.map((st, idx) => {
                                const key = `${res.id}:${idx}`;
                                return (
                                  <label key={key} className="flex items-center gap-2 text-[11px]">
                                    <input
                                      type="checkbox"
                                      checked={!!selectedResourceTasks[key]}
                                      onChange={(e) => setSelectedResourceTasks({ ...selectedResourceTasks, [key]: e.target.checked })}
                                    />
                                    <span>{st.title} ({st.estimated_minutes}m, {st.priority})</span>
                                  </label>
                                );
                              })}
                              <div className="flex flex-wrap gap-1.5">
                                <button
                                  onClick={async () => {
                                    const approved = res.suggested_tasks.filter((_, idx) => selectedResourceTasks[`${res.id}:${idx}`]);
                                    if (approved.length === 0) return;
                                    const r = await apiFetch<{ created_count: number }>(`/study/resources/${res.id}/approve-tasks`, {
                                      method: "POST",
                                      body: JSON.stringify({ tasks: approved }),
                                    });
                                    setResourceMsg(`Added ${r.created_count} approved task(s) to To-Do List.`);
                                    onRefresh();
                                  }}
                                  className="px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px]"
                                >
                                  Add Selected to Tasks
                                </button>
                                <button
                                  onClick={async () => {
                                    const r = await apiFetch<{ created_count: number }>(`/study/resources/${res.id}/approve-tasks`, {
                                      method: "POST",
                                      body: JSON.stringify({ tasks: res.suggested_tasks }),
                                    });
                                    setResourceMsg(`Added ${r.created_count} suggested task(s) to To-Do List.`);
                                    onRefresh();
                                  }}
                                  className="px-2.5 py-1 rounded-lg btn-secondary text-[11px]"
                                >
                                  Add All Suggested
                                </button>
                              </div>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                ))
              )}
            </div>
          )}

          {viewTab === "weekly" && (
            <div className="space-y-4">
              <BulkActionBar
                totalCount={allTopics.length}
                selectedCount={Object.values(selectedTopics).filter(Boolean).length}
                onSelectAll={() => {
                  const next: Record<string, boolean> = {};
                  allTopics.forEach((t) => (next[t.id] = true));
                  setSelectedTopics(next);
                }}
                onDeselectAll={() => setSelectedTopics({})}
                onDeleteSelected={() => {
                  const bulk = allTopics
                    .filter((t) => selectedTopics[t.id])
                    .map((t) => ({ id: t.id, item_type: "study_topic", name: t.title }));
                  onRequestDelete({
                    id: "bulk-topics",
                    item_type: "study_topic",
                    name: `${bulk.length} study topics`,
                    bulkItems: bulk,
                  });
                  setSelectedTopics({});
                }}
              />
              {Array.from(weeksMap.entries()).map(([weekNum, weekTopics]) => (
                <div key={weekNum} className="card-surface p-4 space-y-2.5">
                  <h4 className="font-semibold text-sm text-indigo-500">Week {weekNum}</h4>
                  <div className="space-y-2">
                    {weekTopics.map((t) => (
                      <div key={t.id} className="flex items-center justify-between gap-3 p-3 rounded-xl surface-sub">
                        <div className="flex items-start gap-2.5 min-w-0 flex-1">
                          <input
                            type="checkbox"
                            title="Select for bulk delete"
                            checked={!!selectedTopics[t.id]}
                            onChange={(e) => setSelectedTopics({ ...selectedTopics, [t.id]: e.target.checked })}
                            className="mt-1 accent-rose-500 cursor-pointer"
                          />
                          <input
                            type="checkbox"
                            title="Mark completed"
                            checked={t.is_completed}
                            onChange={() => toggleTopicComplete(t)}
                            className="mt-1 w-4 h-4 accent-indigo-600 cursor-pointer"
                          />
                          <div className="min-w-0 flex-1">
                            <p className={`text-sm font-medium ${t.is_completed ? "line-through text-muted" : ""}`}>
                              Day {t.day_number}: {t.title}
                            </p>
                            <p className="text-[11px] text-muted">
                              {t.scheduled_date} {t.scheduled_start_time} • {t.chapter} • {t.topic_type} • {t.estimated_minutes}m
                              {t.next_revision_date ? ` • Revision: ${t.next_revision_date}` : ""}
                            </p>
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5 shrink-0">
                          <EditButton compact onClick={() => setEditingTopic(t)} />
                          <DeleteButton
                            compact
                            title={`Delete topic "${t.title}"`}
                            onClick={() =>
                              onRequestDelete({ id: t.id, item_type: "study_topic", name: t.title })
                            }
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {viewTab === "daily" && (
            <div className="card-surface p-4 space-y-2">
              {allTopics.map((t) => (
                <div key={t.id} className="flex items-center justify-between p-2.5 rounded-xl surface-sub text-xs">
                  <div className="flex items-center gap-2.5">
                    <CheckCircle2
                      onClick={() => toggleTopicComplete(t)}
                      className={`w-4 h-4 cursor-pointer ${t.is_completed ? "text-emerald-400" : "text-slate-600"}`}
                    />
                    <span className="font-mono text-cyan-400">{t.scheduled_date} {t.scheduled_start_time}</span>
                    <span className={t.is_completed ? "line-through text-muted" : "font-medium"}>{t.title}</span>
                  </div>
                  <span>{t.estimated_minutes}m</span>
                </div>
              ))}
            </div>
          )}

          {viewTab === "subjects" && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {activePlan.subjects.map((subj) => {
                const done = subj.topics.filter((t) => t.is_completed).length;
                const spct = subj.topics.length ? Math.round((done / subj.topics.length) * 100) : 0;
                return (
                  <div key={subj.id} className="card-surface p-4 space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <h4 className="font-semibold text-sm truncate">{subj.name}</h4>
                      <div className="flex items-center gap-2 shrink-0">
                        <span className="text-xs text-muted">{done}/{subj.topics.length} ({spct}%)</span>
                        <DeleteButton
                          compact
                          title={`Delete subject "${subj.name}"`}
                          onClick={() =>
                            onRequestDelete({ id: subj.id, item_type: "study_subject", name: subj.name })
                          }
                        />
                      </div>
                    </div>
                    <div className="h-2 rounded-full btn-secondary overflow-hidden">
                      <div className="h-full bg-emerald-500" style={{ width: `${spct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {viewTab === "source" && (
            <div className="card-surface p-4 space-y-2">
              <div className="flex items-center gap-2 text-xs text-muted">
                <FileText className="w-4 h-4" /> Preserved Original Study Document ({activePlan.line_count} lines)
              </div>
              <pre className="p-3 rounded-xl surface-sub text-xs overflow-auto max-h-96 whitespace-pre-wrap">
                {activePlan.raw_content}
              </pre>
            </div>
          )}
        </div>
      )}

      {/* Edit Topic Modal */}
      {editingTopic && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <form onSubmit={saveTopicEdit} className="card-surface p-6 w-full max-w-md space-y-3">
            <h3 className="font-semibold text-sm">Edit Study Activity</h3>
            <input
              type="text"
              value={editingTopic.title}
              onChange={(e) => setEditingTopic({ ...editingTopic, title: e.target.value })}
              className="w-full px-3 py-2 rounded-xl surface-sub text-sm"
            />
            <div className="grid grid-cols-3 gap-2">
              <input
                type="date"
                value={editingTopic.scheduled_date || ""}
                onChange={(e) => setEditingTopic({ ...editingTopic, scheduled_date: e.target.value })}
                className="px-2 py-2 rounded-lg surface-sub text-xs"
              />
              <input
                type="time"
                value={editingTopic.scheduled_start_time || "09:00"}
                onChange={(e) => setEditingTopic({ ...editingTopic, scheduled_start_time: e.target.value })}
                className="px-2 py-2 rounded-lg surface-sub text-xs"
              />
              <input
                type="number"
                value={editingTopic.estimated_minutes}
                onChange={(e) => setEditingTopic({ ...editingTopic, estimated_minutes: Number(e.target.value) })}
                className="px-2 py-2 rounded-lg surface-sub text-xs"
              />
            </div>
            <textarea
              rows={3}
              value={editingTopic.notes}
              onChange={(e) => setEditingTopic({ ...editingTopic, notes: e.target.value })}
              placeholder="Study notes..."
              className="w-full px-3 py-2 rounded-xl surface-sub text-xs"
            />
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setEditingTopic(null)} className="px-4 py-2 rounded-xl btn-secondary text-xs">
                Cancel
              </button>
              <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs">
                Save
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
