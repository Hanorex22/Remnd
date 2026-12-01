"use client";

import React, { useEffect, useState } from "react";
import { History, Download, Search, RotateCcw, Trash2, AlertTriangle } from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "@/lib/api";
import type { WorkHistoryEntry } from "@/lib/types";

interface WorkHistoryViewProps {
  onRefresh: () => void;
}

interface RecycleBinItem {
  id: string;
  item_type: string;
  name: string;
  category: string;
  deleted_at: string;
  expires_at: string;
}

export function WorkHistoryView({ onRefresh }: WorkHistoryViewProps) {
  const [tab, setTab] = useState<"history" | "recycle">("history");
  const [entries, setEntries] = useState<WorkHistoryEntry[]>([]);
  const [period, setPeriod] = useState("all");
  const [category, setCategory] = useState("");
  const [search, setSearch] = useState("");

  const [recycleItems, setRecycleItems] = useState<RecycleBinItem[]>([]);
  const [selectedBin, setSelectedBin] = useState<Record<string, boolean>>({});
  const [confirmEmpty, setConfirmEmpty] = useState(false);

  const loadHistory = async () => {
    const params = new URLSearchParams({ period });
    if (category.trim()) params.set("category", category.trim());
    if (search.trim()) params.set("search", search.trim());
    const data = await apiFetch<WorkHistoryEntry[]>(`/work-history?${params.toString()}`);
    setEntries(data);
  };

  const loadRecycleBin = async () => {
    const data = await apiFetch<{ items: RecycleBinItem[] }>("/recycle-bin");
    setRecycleItems(data.items);
  };

  useEffect(() => {
    loadHistory().catch(() => undefined);
    loadRecycleBin().catch(() => undefined);
  }, [period]);

  const reopenTask = async (taskId: string) => {
    await apiFetch(`/work-history/reopen/${taskId}`, { method: "POST" });
    onRefresh();
    await loadHistory();
  };

  const restoreSelected = async (itemsToRestore: Array<{ id: string; item_type: string }>) => {
    if (itemsToRestore.length === 0) return;
    await apiFetch("/recycle-bin/restore", {
      method: "POST",
      body: JSON.stringify({ items: itemsToRestore }),
    });
    setSelectedBin({});
    await loadRecycleBin();
    onRefresh();
  };

  const permanentDeleteSelected = async (itemsToDelete: Array<{ id: string; item_type: string }>) => {
    if (itemsToDelete.length === 0) return;
    await apiFetch("/recycle-bin/permanent", {
      method: "DELETE",
      body: JSON.stringify({ items: itemsToDelete }),
    });
    setSelectedBin({});
    await loadRecycleBin();
    onRefresh();
  };

  const emptyBin = async () => {
    await apiFetch("/recycle-bin/empty", { method: "DELETE" });
    setConfirmEmpty(false);
    setSelectedBin({});
    await loadRecycleBin();
    onRefresh();
  };

  const exportCsv = async () => {
    const { access } = getTokens();
    const res = await fetch(`${getApiBase()}/work-history/export/csv`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "lifeos_work_history.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const selectedRefs = recycleItems
    .filter((i) => selectedBin[`${i.item_type}:${i.id}`])
    .map((i) => ({ id: i.id, item_type: i.item_type }));

  return (
    <div className="space-y-4">
      <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setTab("history")}
            className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 ${
              tab === "history" ? "bg-indigo-600 text-white" : "btn-secondary"
            }`}
          >
            <History className="w-4 h-4" /> Work History
          </button>
          <button
            onClick={() => {
              setTab("recycle");
              loadRecycleBin();
            }}
            className={`px-3.5 py-2 rounded-xl text-xs font-medium flex items-center gap-1.5 ${
              tab === "recycle" ? "bg-rose-600 text-white" : "btn-secondary"
            }`}
          >
            <Trash2 className="w-4 h-4" /> Recycle Bin ({recycleItems.length})
          </button>
        </div>
        {tab === "history" && (
          <button onClick={exportCsv} className="px-3.5 py-2 rounded-xl btn-secondary text-xs flex items-center gap-1.5">
            <Download className="w-4 h-4" /> Export CSV
          </button>
        )}
      </div>

      {tab === "history" && (
        <>
          <div className="card-surface p-4 flex flex-wrap items-center gap-2">
            {(["all", "daily", "weekly", "monthly"] as const).map((p) => (
              <button
                key={p}
                onClick={() => setPeriod(p)}
                className={`px-3 py-1.5 rounded-lg text-xs capitalize ${
                  period === p ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
                }`}
              >
                {p}
              </button>
            ))}
            <div className="relative flex-1 min-w-[180px]">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search work history..."
                className="w-full pl-8 pr-3 py-1.5 rounded-lg text-xs"
              />
            </div>
            <input
              type="text"
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              placeholder="Category filter..."
              className="px-3 py-1.5 rounded-lg text-xs"
            />
            <button onClick={loadHistory} className="px-3 py-1.5 rounded-lg bg-indigo-600 text-white text-xs">
              Filter
            </button>
          </div>

          <div className="space-y-2.5">
            {entries.length === 0 ? (
              <div className="card-surface p-10 text-center text-sm text-muted">
                No work history entries yet. Complete a task, study topic, or focus session!
              </div>
            ) : (
              entries.map((item) => (
                <div key={item.id} className="card-surface p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-500/15 text-emerald-500 border border-emerald-500/30">
                        {item.category_name}
                      </span>
                      <h3 className="text-sm font-semibold">{item.task_name}</h3>
                    </div>
                    {item.achievement_details && <p className="text-xs text-muted mt-1">{item.achievement_details}</p>}
                    <p className="text-[11px] text-muted mt-1">
                      Completed: {new Date(item.completion_time).toLocaleString()} • Time spent: {item.time_spent_minutes}m
                      {item.related_study_topic ? ` • Topic: ${item.related_study_topic}` : ""}
                    </p>
                  </div>
                  {item.task_id && (
                    <button
                      onClick={() => reopenTask(item.task_id!)}
                      className="px-3 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1.5 self-start sm:self-center"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Reopen Task
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </>
      )}

      {tab === "recycle" && (
        <div className="card-surface p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h3 className="font-semibold text-sm">Recycle Bin (30-Day Retention)</h3>
              <p className="text-xs text-muted">Restore deleted items or permanently remove them.</p>
            </div>
            <div className="flex flex-wrap gap-2">
              {selectedRefs.length > 0 && (
                <>
                  <button
                    onClick={() => restoreSelected(selectedRefs)}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 text-white text-xs flex items-center gap-1"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Restore Selected ({selectedRefs.length})
                  </button>
                  <button
                    onClick={() => permanentDeleteSelected(selectedRefs)}
                    className="px-3 py-1.5 rounded-lg bg-rose-600 text-white text-xs flex items-center gap-1"
                  >
                    <Trash2 className="w-3.5 h-3.5" /> Permanently Delete ({selectedRefs.length})
                  </button>
                </>
              )}
              {recycleItems.length > 0 && (
                <button
                  onClick={() => setConfirmEmpty(true)}
                  className="px-3 py-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 text-rose-500 text-xs"
                >
                  Empty Recycle Bin
                </button>
              )}
            </div>
          </div>

          {confirmEmpty && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/40 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="text-rose-500 font-medium flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4" /> Permanently purge all {recycleItems.length} items? This cannot be undone.
              </span>
              <div className="flex gap-2">
                <button onClick={() => setConfirmEmpty(false)} className="px-3 py-1 rounded-lg btn-secondary">
                  Cancel
                </button>
                <button onClick={emptyBin} className="px-3 py-1 rounded-lg bg-rose-600 text-white">
                  Confirm Empty
                </button>
              </div>
            </div>
          )}

          {recycleItems.length === 0 ? (
            <p className="text-sm text-muted text-center py-8">Recycle Bin is empty.</p>
          ) : (
            <div className="space-y-2">
              {recycleItems.map((it) => {
                const k = `${it.item_type}:${it.id}`;
                return (
                  <div key={k} className="p-3 rounded-xl surface-sub flex flex-wrap items-center justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0 flex-1">
                      <input
                        type="checkbox"
                        checked={!!selectedBin[k]}
                        onChange={(e) => setSelectedBin({ ...selectedBin, [k]: e.target.checked })}
                      />
                      <div className="min-w-0">
                        <p className="text-sm font-medium truncate">{it.name}</p>
                        <p className="text-[11px] text-muted">
                          {it.category} • Deleted: {it.deleted_at ? new Date(it.deleted_at).toLocaleString() : ""}
                        </p>
                      </div>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        onClick={() => restoreSelected([{ id: it.id, item_type: it.item_type }])}
                        className="px-2.5 py-1 rounded-lg bg-emerald-500/15 text-emerald-500 text-xs flex items-center gap-1"
                      >
                        <RotateCcw className="w-3.5 h-3.5" /> Restore
                      </button>
                      <button
                        onClick={() => permanentDeleteSelected([{ id: it.id, item_type: it.item_type }])}
                        className="px-2.5 py-1 rounded-lg bg-rose-500/10 border border-rose-500/35 text-rose-500 text-xs flex items-center gap-1"
                      >
                        <Trash2 className="w-3.5 h-3.5" /> Delete Forever
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
