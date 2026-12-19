"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  FileEdit,
  Plus,
  FolderPlus,
  Folder,
  Pin,
  Star,
  Archive,
  Bell,
  Copy,
  Download,
  Upload,
  Sparkles,
  Search,
  RotateCcw,
  Bold,
  Italic,
  Underline,
  Strikethrough,
  List,
  ListOrdered,
  CheckSquare,
  AlignLeft,
  AlignCenter,
  AlignRight,
  Code,
  Quote,
  Minus,
  Table,
  Link2,
  Undo2,
  Redo2,
  Paperclip,
} from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "@/lib/api";
import { DeleteButton, PendingDeleteTarget } from "@/components/DeleteSystem";

interface NoteFolder {
  id: string;
  name: string;
  parent_id?: string | null;
  color: string;
}

interface NoteReminderInfo {
  id: string;
  enabled: boolean;
  reminder_date: string;
  exact_time: string;
  repeat_interval_type: string;
  repeat_interval_value: number;
  repeat_frequency_limit?: number | null;
  notification_sound: string;
  snooze_duration_minutes: number;
}

interface NotepadNote {
  id: string;
  folder_id?: string | null;
  study_topic_id?: string | null;
  title: string;
  content: string;
  content_html: string;
  editor_mode: "rich" | "markdown";
  tags: string[];
  is_pinned: boolean;
  is_favorite: boolean;
  is_archived: boolean;
  word_count: number;
  char_count: number;
  updated_at: string;
  version_history?: Array<{ saved_at: string; title: string; content: string }>;
  reminder?: NoteReminderInfo | null;
  attachments?: Array<{ id: string; file_name: string; size_bytes: number }>;
}

interface NotepadViewProps {
  onRefresh: () => void;
  onRequestDelete: (target: PendingDeleteTarget) => void;
}

export function NotepadView({ onRefresh, onRequestDelete }: NotepadViewProps) {
  const [notes, setNotes] = useState<NotepadNote[]>([]);
  const [folders, setFolders] = useState<NoteFolder[]>([]);
  const [filterView, setFilterView] = useState<"all" | "recent" | "pinned" | "favorites" | "archived" | "trash">("all");
  const [selectedFolderId, setSelectedFolderId] = useState<string>("");
  const [search, setSearch] = useState("");
  const [activeNote, setActiveNote] = useState<NotepadNote | null>(null);
  const [mobileShowEditor, setMobileShowEditor] = useState(false);

  const [saveStatus, setSaveStatus] = useState<"Saved" | "Saving..." | "Offline – Waiting to Sync" | "Save Failed – Retry">("Saved");
  const [newFolderName, setNewFolderName] = useState("");
  const [newFolderParentId, setNewFolderParentId] = useState("");
  const [renamingFolderId, setRenamingFolderId] = useState<string | null>(null);
  const [renameFolderText, setRenameFolderText] = useState("");
  const [deleteFolderTarget, setDeleteFolderTarget] = useState<NoteFolder | null>(null);
  const [moveFolderId, setMoveFolderId] = useState<string>("");
  const [newTagInput, setNewTagInput] = useState("");
  const [duplicateGroups, setDuplicateGroups] = useState<Array<{ reason: string; notes: Array<{ id: string; title: string }> }> | null>(null);
  const [historyOpen, setHistoryOpen] = useState(false);

  // Find & Replace
  const [showFindReplace, setShowFindReplace] = useState(false);
  const [findText, setFindText] = useState("");
  const [replaceText, setReplaceText] = useState("");

  // Individual Note Reminder Modal
  const [reminderModalOpen, setReminderModalOpen] = useState(false);
  const [remEnabled, setRemEnabled] = useState(false);
  const [remDate, setRemDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [remTime, setRemTime] = useState("09:00");
  const [remRepeatType, setRemRepeatType] = useState("none");
  const [remRepeatVal, setRemRepeatVal] = useState(15);
  const [remMaxCount, setRemMaxCount] = useState<number | "">("");
  const [remSound, setRemSound] = useState("chime");
  const [remSnooze, setRemSnooze] = useState(10);

  // AI Suggestion Drawer
  const [aiSuggestion, setAiSuggestion] = useState<{
    action: string;
    suggestion?: string;
    suggested_tasks?: Array<{ title: string; priority: string; estimated_minutes: number; already_exists: boolean }>;
    proposed_plan?: { title: string; raw_content: string };
  } | null>(null);

  const editorRef = useRef<HTMLDivElement | null>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const loadData = async () => {
    const params = new URLSearchParams({ filter_view: filterView });
    if (selectedFolderId) params.set("folder_id", selectedFolderId);
    if (search.trim()) params.set("search", search.trim());
    const [nRes, fRes] = await Promise.all([
      apiFetch<NotepadNote[]>(`/notepad/notes?${params.toString()}`),
      apiFetch<NoteFolder[]>("/notepad/folders"),
    ]);
    setNotes(nRes);
    setFolders(fRes);
    if (activeNote) {
      const updated = nRes.find((x) => x.id === activeNote.id);
      if (updated) setActiveNote(updated);
    } else if (nRes.length > 0) {
      setActiveNote(nRes[0]);
    }
  };

  useEffect(() => {
    loadData().catch(() => undefined);
  }, [filterView, selectedFolderId]);

  useEffect(() => {
    if (editorRef.current && activeNote && activeNote.editor_mode === "rich") {
      if (editorRef.current.innerHTML !== (activeNote.content_html || activeNote.content)) {
        editorRef.current.innerHTML = activeNote.content_html || activeNote.content.replace(/\n/g, "<br/>");
      }
    }
  }, [activeNote?.id, activeNote?.editor_mode]);

  const createNewNote = async () => {
    const created = await apiFetch<NotepadNote>("/notepad/notes", {
      method: "POST",
      body: JSON.stringify({
        title: "Untitled Note",
        content: "",
        content_html: "",
        folder_id: selectedFolderId || null,
        is_quick_draft: true,
      }),
    });
    setActiveNote(created);
    await loadData();
  };

  const syncPendingDrafts = async () => {
    try {
      const raw = localStorage.getItem("lifeos_notepad_pending_sync");
      if (!raw) return;
      const pending = JSON.parse(raw) as Record<string, Partial<NotepadNote>>;
      const entries = Object.entries(pending);
      if (entries.length === 0) return;
      if (typeof navigator !== "undefined" && !navigator.onLine) return;
      setSaveStatus("Saving...");
      for (const [noteId, patch] of entries) {
        const saved = await apiFetch<NotepadNote>(`/notepad/notes/${noteId}`, {
          method: "PATCH",
          body: JSON.stringify(patch),
        });
        setNotes((prev) => prev.map((x) => (x.id === saved.id ? saved : x)));
        if (activeNote?.id === saved.id) setActiveNote(saved);
        delete pending[noteId];
      }
      localStorage.setItem("lifeos_notepad_pending_sync", JSON.stringify(pending));
      setSaveStatus("Saved");
    } catch {
      setSaveStatus("Save Failed – Retry");
    }
  };

  useEffect(() => {
    const onOnline = () => {
      syncPendingDrafts().catch(() => undefined);
    };
    window.addEventListener("online", onOnline);
    return () => window.removeEventListener("online", onOnline);
  }, []);

  const scheduleAutosave = (note: NotepadNote, patch: Partial<NotepadNote>) => {
    const merged = { ...note, ...patch };
    setActiveNote(merged);
    try {
      localStorage.setItem(`lifeos_note_draft_${note.id}`, JSON.stringify(merged));
    } catch {}

    const queuePending = () => {
      try {
        const raw = localStorage.getItem("lifeos_notepad_pending_sync");
        const pending = raw ? (JSON.parse(raw) as Record<string, Partial<NotepadNote>>) : {};
        pending[note.id] = { ...(pending[note.id] || {}), ...patch };
        localStorage.setItem("lifeos_notepad_pending_sync", JSON.stringify(pending));
      } catch {}
    };

    if (typeof navigator !== "undefined" && !navigator.onLine) {
      queuePending();
      setSaveStatus("Offline – Waiting to Sync");
      return;
    }
    setSaveStatus("Saving...");

    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      if (typeof navigator !== "undefined" && !navigator.onLine) {
        queuePending();
        setSaveStatus("Offline – Waiting to Sync");
        return;
      }
      try {
        const saved = await apiFetch<NotepadNote>(`/notepad/notes/${note.id}`, {
          method: "PATCH",
          body: JSON.stringify(patch),
        });
        setSaveStatus("Saved");
        setNotes((prev) => prev.map((x) => (x.id === saved.id ? saved : x)));
      } catch {
        queuePending();
        setSaveStatus("Save Failed – Retry");
      }
    }, 600);
  };

  const execFormat = (cmd: string, value?: string) => {
    document.execCommand(cmd, false, value);
    if (editorRef.current && activeNote) {
      const html = editorRef.current.innerHTML;
      const text = editorRef.current.innerText;
      scheduleAutosave(activeNote, { content: text, content_html: html });
    }
  };

  const openReminderModal = (note: NotepadNote) => {
    const r = note.reminder;
    setRemEnabled(r ? r.enabled : false);
    setRemDate(r?.reminder_date || new Date().toISOString().slice(0, 10));
    setRemTime(r?.exact_time || "09:00");
    setRemRepeatType(r?.repeat_interval_type || "none");
    setRemRepeatVal(r?.repeat_interval_value || 15);
    setRemMaxCount(r?.repeat_frequency_limit ?? "");
    setRemSound(r?.notification_sound || "chime");
    setRemSnooze(r?.snooze_duration_minutes || 10);
    setReminderModalOpen(true);
  };

  const saveReminderConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeNote) return;
    await apiFetch(`/notepad/notes/${activeNote.id}/reminder`, {
      method: "PUT",
      body: JSON.stringify({
        enabled: remEnabled,
        reminder_date: remDate,
        exact_time: remTime,
        repeat_interval_type: remRepeatType,
        repeat_interval_value: remRepeatType === "none" ? 0 : remRepeatVal,
        repeat_frequency_limit: remMaxCount === "" ? null : Number(remMaxCount),
        notification_sound: remSound,
        snooze_duration_minutes: remSnooze,
      }),
    });
    setReminderModalOpen(false);
    await loadData();
    onRefresh();
  };

  const runAI = async (action: string) => {
    if (!activeNote) return;
    const res = await apiFetch<NonNullable<typeof aiSuggestion>>(`/notepad/notes/${activeNote.id}/ai`, {
      method: "POST",
      body: JSON.stringify({ action }),
    });
    setAiSuggestion(res);
  };

  const approveSuggestedTasks = async () => {
    if (!aiSuggestion?.suggested_tasks) return;
    for (const st of aiSuggestion.suggested_tasks) {
      if (!st.already_exists) {
        await apiFetch("/tasks", {
          method: "POST",
          body: JSON.stringify({ title: st.title, priority: st.priority, estimated_minutes: st.estimated_minutes }),
        });
      }
    }
    setAiSuggestion(null);
    onRefresh();
  };

  const approveStudyPlan = async () => {
    if (!aiSuggestion?.proposed_plan) return;
    await apiFetch("/study/plans", {
      method: "POST",
      body: JSON.stringify({
        title: aiSuggestion.proposed_plan.title,
        raw_content: aiSuggestion.proposed_plan.raw_content,
        start_date: new Date().toISOString().slice(0, 10),
        available_hours_per_day: 2,
      }),
    });
    setAiSuggestion(null);
    onRefresh();
  };

  const exportNoteFile = async (fmt: "txt" | "md" | "pdf" | "docx") => {
    if (!activeNote) return;
    const { access } = getTokens();
    const res = await fetch(`${getApiBase()}/notepad/notes/${activeNote.id}/export?format=${fmt}`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${activeNote.title}.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const importNoteFile = async (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const { access } = getTokens();
    const res = await fetch(`${getApiBase()}/notepad/import`, {
      method: "POST",
      headers: access ? { Authorization: `Bearer ${access}` } : {},
      body: fd,
    });
    const created = await res.json();
    setActiveNote(created);
    setMobileShowEditor(true);
    await loadData();
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 min-h-[calc(100dvh-11rem)]">
      {/* Left Panel: Folders, Filters & Notes List */}
      <div className={`lg:col-span-4 xl:col-span-3 space-y-3 ${mobileShowEditor ? "hidden lg:block" : "block"}`}>
        <div className="card-surface p-3 space-y-2">
          <div className="flex gap-2">
            <button
              onClick={createNewNote}
              className="flex-1 py-2 px-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center justify-center gap-1.5"
            >
              <Plus className="w-4 h-4" /> New Note
            </button>
            <label className="px-3 py-2 rounded-xl btn-secondary text-xs flex items-center gap-1 cursor-pointer" title="Import TXT/MD">
              <Upload className="w-3.5 h-3.5" />
              <input type="file" accept=".txt,.md,.markdown" className="hidden" onChange={(e) => e.target.files?.[0] && importNoteFile(e.target.files[0])} />
            </label>
          </div>

          <div className="relative">
            <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-2.5" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && loadData()}
              placeholder="Search notes..."
              className="w-full pl-8 pr-2.5 py-1.5 rounded-lg text-xs"
            />
          </div>

          <div className="grid grid-cols-3 gap-1">
            {(["all", "recent", "pinned", "favorites", "archived", "trash"] as const).map((v) => (
              <button
                key={v}
                onClick={() => {
                  setFilterView(v);
                  setSelectedFolderId("");
                }}
                className={`px-2 py-1 rounded-lg text-[11px] capitalize ${
                  filterView === v && !selectedFolderId ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
                }`}
              >
                {v}
              </button>
            ))}
          </div>
        </div>

        {/* Folders */}
        <div className="card-surface p-3 space-y-2">
          <div className="flex items-center justify-between">
            <p className="text-[11px] font-semibold uppercase text-muted">Folders</p>
            <button
              onClick={async () => {
                const res = await apiFetch<{ duplicate_groups: Array<{ reason: string; notes: Array<{ id: string; title: string }> }> }>("/notepad/notes/duplicates");
                setDuplicateGroups(res.duplicate_groups);
              }}
              className="text-[10px] text-indigo-400 hover:underline"
            >
              Find Duplicates
            </button>
          </div>
          {duplicateGroups && (
            <div className="p-2 rounded-lg surface-sub text-[11px] space-y-1">
              <div className="flex justify-between items-center">
                <span className="font-semibold">Duplicates ({duplicateGroups.length})</span>
                <button onClick={() => setDuplicateGroups(null)} className="text-muted">×</button>
              </div>
              {duplicateGroups.length === 0 ? (
                <p className="text-muted">No duplicate notes detected.</p>
              ) : (
                duplicateGroups.map((g, idx) => (
                  <p key={idx} className="text-amber-500">
                    {g.reason}: {g.notes.map((n) => n.title).join(", ")}
                  </p>
                ))
              )}
            </div>
          )}
          <div className="space-y-1 max-h-40 overflow-y-auto">
            {folders.map((f) => (
              <div key={f.id} className={`flex items-center justify-between gap-1 ${f.parent_id ? "pl-3" : ""}`}>
                {renamingFolderId === f.id ? (
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      if (!renameFolderText.trim()) return;
                      await apiFetch(`/notepad/folders/${f.id}`, {
                        method: "PATCH",
                        body: JSON.stringify({ name: renameFolderText.trim() }),
                      });
                      setRenamingFolderId(null);
                      await loadData();
                    }}
                    className="flex-1 flex gap-1"
                  >
                    <input
                      type="text"
                      value={renameFolderText}
                      onChange={(e) => setRenameFolderText(e.target.value)}
                      className="flex-1 px-2 py-1 rounded text-xs"
                      autoFocus
                    />
                    <button type="submit" className="px-2 py-1 rounded bg-indigo-600 text-white text-[10px]">OK</button>
                  </form>
                ) : (
                  <button
                    onClick={() => {
                      setSelectedFolderId(f.id);
                      setFilterView("all");
                    }}
                    className={`flex-1 text-left px-2.5 py-1.5 rounded-lg text-xs flex items-center gap-1.5 truncate ${
                      selectedFolderId === f.id ? "bg-indigo-600 text-white" : "hover:bg-[var(--bg-muted)]"
                    }`}
                  >
                    <Folder className="w-3.5 h-3.5 shrink-0" />
                    <span className="truncate">{f.name}</span>
                  </button>
                )}
                <button
                  onClick={() => {
                    setRenamingFolderId(f.id);
                    setRenameFolderText(f.name);
                  }}
                  title="Rename folder"
                  className="px-1.5 py-0.5 rounded btn-secondary text-[10px]"
                >
                  Edit
                </button>
                <DeleteButton
                  compact
                  label=""
                  title={`Delete folder "${f.name}" (notes preserved)`}
                  onClick={() => setDeleteFolderTarget(f)}
                />
              </div>
            ))}
          </div>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              if (!newFolderName.trim()) return;
              await apiFetch("/notepad/folders", {
                method: "POST",
                body: JSON.stringify({ name: newFolderName.trim(), parent_id: newFolderParentId || null }),
              });
              setNewFolderName("");
              setNewFolderParentId("");
              await loadData();
            }}
            className="space-y-1 pt-1 border-t border-theme"
          >
            <div className="flex gap-1">
              <input
                type="text"
                value={newFolderName}
                onChange={(e) => setNewFolderName(e.target.value)}
                placeholder="New folder..."
                className="flex-1 px-2 py-1 rounded-lg text-xs"
              />
              <button type="submit" className="px-2 py-1 rounded-lg btn-secondary text-xs">
                <FolderPlus className="w-3.5 h-3.5" />
              </button>
            </div>
            {folders.length > 0 && (
              <select
                value={newFolderParentId}
                onChange={(e) => setNewFolderParentId(e.target.value)}
                className="w-full px-2 py-1 rounded-lg text-[11px]"
              >
                <option value="">Top-level folder</option>
                {folders.map((f) => (
                  <option key={f.id} value={f.id}>Inside: {f.name}</option>
                ))}
              </select>
            )}
          </form>
        </div>

        {/* Notes List */}
        <div className="card-surface p-2 space-y-1.5 max-h-[380px] overflow-y-auto">
          {notes.length === 0 ? (
            <p className="text-xs text-muted text-center py-6">No notes in this view.</p>
          ) : (
            notes.map((n) => (
              <div
                key={n.id}
                onClick={() => {
                  setActiveNote(n);
                  setMobileShowEditor(true);
                }}
                className={`p-2.5 rounded-xl cursor-pointer border transition ${
                  activeNote?.id === n.id ? "border-indigo-500 bg-indigo-500/10" : "surface-sub"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold truncate">{n.title || "Untitled Note"}</span>
                  <div className="flex items-center gap-1 shrink-0">
                    {n.reminder?.enabled && <Bell className="w-3 h-3 text-amber-500" />}
                    {filterView === "trash" ? (
                      <button
                        onClick={async (e) => {
                          e.stopPropagation();
                          await apiFetch(`/notepad/notes/${n.id}/restore`, { method: "POST" });
                          await loadData();
                        }}
                        className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-500 text-[10px]"
                      >
                        Restore
                      </button>
                    ) : (
                      <DeleteButton
                        compact
                        label=""
                        title={`Delete note "${n.title}"`}
                        onClick={() => onRequestDelete({ id: n.id, item_type: "note", name: n.title })}
                      />
                    )}
                  </div>
                </div>
                <p className="text-[11px] text-muted truncate mt-0.5">{n.content || "Empty note..."}</p>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main Writing Panel */}
      <div className={`lg:col-span-8 xl:col-span-9 flex flex-col gap-3 min-w-0 ${mobileShowEditor ? "flex" : "hidden lg:flex"}`}>
        {!activeNote ? (
          <div className="card-surface p-12 text-center space-y-3">
            <FileEdit className="w-8 h-8 text-indigo-400 mx-auto" />
            <p className="text-sm text-muted">Select a note or click &quot;New Note&quot; to start writing.</p>
          </div>
        ) : (
          <div className="card-surface p-3 sm:p-5 flex-1 flex flex-col gap-3 min-w-0">
            {/* Mobile Back Button */}
            <button
              type="button"
              onClick={() => setMobileShowEditor(false)}
              className="lg:hidden self-start px-3 py-1.5 rounded-lg btn-secondary text-xs font-medium flex items-center gap-1.5 touch-target"
            >
              ← Back to Notes
            </button>
            {/* Note Heading & Direct Action Buttons */}
            <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-theme">
              <input
                type="text"
                value={activeNote.title}
                onChange={(e) => scheduleAutosave(activeNote, { title: e.target.value })}
                placeholder="Note title..."
                className="flex-1 min-w-0 w-full sm:w-auto px-3 py-2 rounded-xl text-base font-semibold"
              />
              <div className="flex flex-wrap items-center gap-1.5">
                <button
                  onClick={() => scheduleAutosave(activeNote, { is_pinned: !activeNote.is_pinned })}
                  className={`px-2.5 py-1.5 rounded-lg text-xs flex items-center gap-1 ${activeNote.is_pinned ? "bg-amber-500/20 text-amber-500" : "btn-secondary"}`}
                >
                  <Pin className="w-3.5 h-3.5" /> Pin
                </button>
                <button
                  onClick={() => scheduleAutosave(activeNote, { is_favorite: !activeNote.is_favorite })}
                  className={`px-2.5 py-1.5 rounded-lg text-xs flex items-center gap-1 ${activeNote.is_favorite ? "bg-indigo-500/20 text-indigo-500" : "btn-secondary"}`}
                >
                  <Star className="w-3.5 h-3.5" /> Favorite
                </button>
                <button
                  onClick={() => openReminderModal(activeNote)}
                  className={`px-2.5 py-1.5 rounded-lg text-xs flex items-center gap-1 ${
                    activeNote.reminder?.enabled ? "bg-emerald-500/20 text-emerald-500 border border-emerald-500/40" : "btn-secondary"
                  }`}
                >
                  <Bell className="w-3.5 h-3.5" /> Reminder: {activeNote.reminder?.enabled ? "ON" : "OFF"}
                </button>
                <button
                  onClick={() => scheduleAutosave(activeNote, { is_archived: !activeNote.is_archived })}
                  className="px-2.5 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1"
                >
                  <Archive className="w-3.5 h-3.5" /> Archive
                </button>
                <button
                  onClick={async () => {
                    const dup = await apiFetch<NotepadNote>(`/notepad/notes/${activeNote.id}/duplicate`, { method: "POST" });
                    setActiveNote(dup);
                    await loadData();
                  }}
                  className="px-2.5 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1"
                >
                  <Copy className="w-3.5 h-3.5" /> Duplicate
                </button>
                <DeleteButton
                  title={`Delete note "${activeNote.title}"`}
                  onClick={() => onRequestDelete({ id: activeNote.id, item_type: "note", name: activeNote.title })}
                />
              </div>
            </div>

            {/* Metadata & Folder & Mode Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={activeNote.folder_id || ""}
                  onChange={(e) => scheduleAutosave(activeNote, { folder_id: e.target.value || null })}
                  className="px-2.5 py-1 rounded-lg text-xs"
                >
                  <option value="">No Folder</option>
                  {folders.map((f) => (
                    <option key={f.id} value={f.id}>{f.name}</option>
                  ))}
                </select>
                <button
                  onClick={() =>
                    scheduleAutosave(activeNote, { editor_mode: activeNote.editor_mode === "rich" ? "markdown" : "rich" })
                  }
                  className="px-2.5 py-1 rounded-lg btn-secondary text-xs"
                >
                  Mode: {activeNote.editor_mode === "rich" ? "Rich Text" : "Markdown"}
                </button>
                <button onClick={() => setShowFindReplace(!showFindReplace)} className="px-2.5 py-1 rounded-lg btn-secondary text-xs">
                  Find &amp; Replace
                </button>
                <label className="px-2.5 py-1 rounded-lg btn-secondary text-xs flex items-center gap-1 cursor-pointer">
                  <Paperclip className="w-3 h-3" /> Attach
                  <input
                    type="file"
                    className="hidden"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      const fd = new FormData();
                      fd.append("file", f);
                      const { access } = getTokens();
                      await fetch(`${getApiBase()}/notepad/notes/${activeNote.id}/attachments`, {
                        method: "POST",
                        headers: access ? { Authorization: `Bearer ${access}` } : {},
                        body: fd,
                      });
                      await loadData();
                    }}
                  />
                </label>
              </div>
              <div className="flex items-center gap-3 text-muted">
                {saveStatus === "Save Failed – Retry" ? (
                  <button onClick={() => syncPendingDrafts()} className="text-rose-500 underline font-medium">
                    {saveStatus}
                  </button>
                ) : (
                  <span className={saveStatus === "Saved" ? "text-emerald-500" : "text-amber-500"}>{saveStatus}</span>
                )}
                <button
                  onClick={async () => {
                    const saved = await apiFetch<NotepadNote>(`/notepad/notes/${activeNote.id}`, {
                      method: "PATCH",
                      body: JSON.stringify({ save_snapshot: true }),
                    });
                    setActiveNote(saved);
                    setHistoryOpen(true);
                  }}
                  className="px-2 py-0.5 rounded btn-secondary text-[11px]"
                >
                  History ({activeNote.version_history?.length || 0})
                </button>
                <span>{activeNote.word_count} words • {activeNote.char_count} chars</span>
                <span>Edited: {new Date(activeNote.updated_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</span>
              </div>
            </div>

            {/* Tags Bar */}
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              {(activeNote.tags || []).map((tg) => (
                <span key={tg} className="px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-400 text-[11px] flex items-center gap-1">
                  #{tg}
                  <button
                    onClick={() => scheduleAutosave(activeNote, { tags: activeNote.tags.filter((x) => x !== tg) })}
                    className="hover:text-rose-400"
                  >
                    ×
                  </button>
                </span>
              ))}
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const t = newTagInput.trim();
                  if (!t || (activeNote.tags || []).includes(t)) return;
                  scheduleAutosave(activeNote, { tags: [...(activeNote.tags || []), t] });
                  setNewTagInput("");
                }}
                className="flex items-center gap-1"
              >
                <input
                  type="text"
                  value={newTagInput}
                  onChange={(e) => setNewTagInput(e.target.value)}
                  placeholder="+ Add tag..."
                  className="px-2 py-0.5 rounded-lg text-[11px] w-24"
                />
              </form>
            </div>

            {showFindReplace && (
              <div className="flex flex-wrap gap-2 p-2.5 rounded-xl surface-sub text-xs">
                <input type="text" value={findText} onChange={(e) => setFindText(e.target.value)} placeholder="Find..." className="px-2.5 py-1 rounded-lg text-xs" />
                <input type="text" value={replaceText} onChange={(e) => setReplaceText(e.target.value)} placeholder="Replace with..." className="px-2.5 py-1 rounded-lg text-xs" />
                <button
                  onClick={() => {
                    if (!findText) return;
                    const updated = activeNote.content.split(findText).join(replaceText);
                    const updatedHtml = (activeNote.content_html || activeNote.content).split(findText).join(replaceText);
                    if (editorRef.current) editorRef.current.innerHTML = updatedHtml;
                    scheduleAutosave(activeNote, { content: updated, content_html: updatedHtml });
                  }}
                  className="px-3 py-1 rounded-lg bg-indigo-600 text-white"
                >
                  Replace All
                </button>
              </div>
            )}

            {/* Rich Text Formatting Toolbar */}
            {activeNote.editor_mode === "rich" && (
              <div className="flex flex-nowrap sm:flex-wrap items-center gap-1 p-2 rounded-xl surface-sub overflow-x-auto no-scrollbar">
                <button type="button" onClick={() => execFormat("bold")} title="Bold" className="p-1.5 rounded btn-secondary border-0"><Bold className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("italic")} title="Italic" className="p-1.5 rounded btn-secondary border-0"><Italic className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("underline")} title="Underline" className="p-1.5 rounded btn-secondary border-0"><Underline className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("strikeThrough")} title="Strikethrough" className="p-1.5 rounded btn-secondary border-0"><Strikethrough className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("formatBlock", "H2")} title="Heading" className="px-2 py-1 rounded btn-secondary border-0 text-xs font-bold">H1</button>
                <button type="button" onClick={() => execFormat("formatBlock", "H3")} title="Subheading" className="px-2 py-1 rounded btn-secondary border-0 text-xs font-semibold">H2</button>
                <button type="button" onClick={() => execFormat("insertUnorderedList")} title="Bullet List" className="p-1.5 rounded btn-secondary border-0"><List className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("insertOrderedList")} title="Numbered List" className="p-1.5 rounded btn-secondary border-0"><ListOrdered className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("insertHTML", "<div>☐ Checklist item</div>")} title="Checklist" className="p-1.5 rounded btn-secondary border-0"><CheckSquare className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("justifyLeft")} title="Align Left" className="p-1.5 rounded btn-secondary border-0"><AlignLeft className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("justifyCenter")} title="Align Center" className="p-1.5 rounded btn-secondary border-0"><AlignCenter className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("justifyRight")} title="Align Right" className="p-1.5 rounded btn-secondary border-0"><AlignRight className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("formatBlock", "PRE")} title="Code Block" className="p-1.5 rounded btn-secondary border-0"><Code className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("formatBlock", "BLOCKQUOTE")} title="Blockquote" className="p-1.5 rounded btn-secondary border-0"><Quote className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("insertHorizontalRule")} title="Divider" className="p-1.5 rounded btn-secondary border-0"><Minus className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("insertHTML", "<table><tr><td>Cell 1</td><td>Cell 2</td></tr></table>")} title="Table" className="p-1.5 rounded btn-secondary border-0"><Table className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => { const u = prompt("Enter URL:"); if (u) execFormat("createLink", u); }} title="Hyperlink" className="p-1.5 rounded btn-secondary border-0"><Link2 className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("hiliteColor", "#fef08a")} title="Highlight" className="px-2 py-1 rounded btn-secondary border-0 text-[11px]">HL</button>
                <input
                  type="color"
                  title="Text Color"
                  onChange={(e) => execFormat("foreColor", e.target.value)}
                  className="w-6 h-6 p-0 border-0 rounded cursor-pointer bg-transparent"
                />
                <button type="button" onClick={() => execFormat("selectAll")} title="Select All" className="px-2 py-1 rounded btn-secondary border-0 text-[11px]">All</button>
                <button type="button" onClick={() => execFormat("copy")} title="Copy" className="px-2 py-1 rounded btn-secondary border-0 text-[11px]">Copy</button>
                <button type="button" onClick={() => execFormat("undo")} title="Undo" className="p-1.5 rounded btn-secondary border-0"><Undo2 className="w-3.5 h-3.5" /></button>
                <button type="button" onClick={() => execFormat("redo")} title="Redo" className="p-1.5 rounded btn-secondary border-0"><Redo2 className="w-3.5 h-3.5" /></button>
              </div>
            )}

            {/* Writing Surface */}
            {activeNote.editor_mode === "rich" ? (
              <div
                ref={editorRef}
                contentEditable
                suppressContentEditableWarning
                onInput={(e) => {
                  const el = e.currentTarget;
                  scheduleAutosave(activeNote, { content: el.innerText, content_html: el.innerHTML });
                }}
                className="flex-1 min-h-[280px] p-4 rounded-xl border border-theme bg-[var(--input-background)] text-[var(--input-text)] text-sm leading-relaxed focus:outline-none overflow-y-auto"
              />
            ) : (
              <textarea
                rows={14}
                value={activeNote.content}
                onChange={(e) => scheduleAutosave(activeNote, { content: e.target.value })}
                placeholder="Write Markdown notes..."
                className="flex-1 min-h-[280px] p-4 rounded-xl text-sm font-mono leading-relaxed"
              />
            )}

            {/* AI Tools & Export Row */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-theme">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-xs text-muted flex items-center gap-1"><Sparkles className="w-3.5 h-3.5 text-indigo-400" /> AI:</span>
                {[
                  { id: "summarize", label: "Summarize" },
                  { id: "improve", label: "Improve" },
                  { id: "extract_points", label: "Key Points" },
                  { id: "checklist", label: "Checklist" },
                  { id: "explain", label: "Explain" },
                  { id: "suggest_tasks", label: "To Tasks" },
                  { id: "suggest_study_plan", label: "To Study Plan" },
                ].map((b) => (
                  <button key={b.id} onClick={() => runAI(b.id)} className="px-2.5 py-1 rounded-lg btn-secondary text-[11px]">
                    {b.label}
                  </button>
                ))}
              </div>
              <div className="flex items-center gap-1.5">
                {(["txt", "md", "pdf", "docx"] as const).map((fmt) => (
                  <button key={fmt} onClick={() => exportNoteFile(fmt)} className="px-2 py-1 rounded-lg btn-secondary text-[11px] uppercase flex items-center gap-1">
                    <Download className="w-3 h-3" /> {fmt}
                  </button>
                ))}
              </div>
            </div>

            {aiSuggestion && (
              <div className="p-4 rounded-xl surface-sub border-indigo-500/40 space-y-2 text-xs">
                <div className="flex justify-between items-center">
                  <strong className="text-indigo-500">AI Suggestion (Approval Required – Original Note Preserved)</strong>
                  <button onClick={() => setAiSuggestion(null)} className="text-muted">Close</button>
                </div>
                {aiSuggestion.suggestion && (
                  <>
                    <pre className="whitespace-pre-wrap font-sans">{aiSuggestion.suggestion}</pre>
                    <button
                      onClick={() => {
                        const appended = `${activeNote.content}\n\n${aiSuggestion.suggestion}`;
                        scheduleAutosave(activeNote, { content: appended, content_html: appended.replace(/\n/g, "<br/>") });
                        setAiSuggestion(null);
                      }}
                      className="px-3 py-1 rounded-lg bg-indigo-600 text-white"
                    >
                      Append Suggestion to Note
                    </button>
                  </>
                )}
                {aiSuggestion.suggested_tasks && (
                  <>
                    <div className="space-y-1">
                      {aiSuggestion.suggested_tasks.map((t, i) => (
                        <p key={i}>• {t.title} {t.already_exists ? "(Already exists)" : ""}</p>
                      ))}
                    </div>
                    <button onClick={approveSuggestedTasks} className="px-3 py-1 rounded-lg bg-emerald-600 text-white">
                      Approve &amp; Add Tasks
                    </button>
                  </>
                )}
                {aiSuggestion.proposed_plan && (
                  <button onClick={approveStudyPlan} className="px-3 py-1 rounded-lg bg-emerald-600 text-white">
                    Approve &amp; Create Study Plan &quot;{aiSuggestion.proposed_plan.title}&quot;
                  </button>
                )}
              </div>
            )}
          </div>
        )}
      </div>

      {/* Delete Folder Prompt (Never deletes notes) */}
      {deleteFolderTarget && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="card-surface p-6 w-full max-w-md space-y-3">
            <h3 className="font-semibold text-sm">Delete Folder &quot;{deleteFolderTarget.name}&quot;?</h3>
            <p className="text-xs text-muted">Notes inside this folder will NOT be deleted. Choose where to move them:</p>
            <select value={moveFolderId} onChange={(e) => setMoveFolderId(e.target.value)} className="w-full px-3 py-2 rounded-xl text-xs">
              <option value="">Default Notes Root</option>
              {folders.filter((f) => f.id !== deleteFolderTarget.id).map((f) => (
                <option key={f.id} value={f.id}>{f.name}</option>
              ))}
            </select>
            <div className="flex justify-end gap-2">
              <button onClick={() => setDeleteFolderTarget(null)} className="px-4 py-2 rounded-xl btn-secondary text-xs">Cancel</button>
              <button
                onClick={async () => {
                  const q = moveFolderId ? `?move_to_folder_id=${moveFolderId}` : "";
                  await apiFetch(`/notepad/folders/${deleteFolderTarget.id}${q}`, { method: "DELETE" });
                  setDeleteFolderTarget(null);
                  setSelectedFolderId("");
                  await loadData();
                }}
                className="px-4 py-2 rounded-xl bg-rose-600 text-white text-xs"
              >
                Delete Folder &amp; Move Notes
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Individual Note Reminder Modal */}
      {reminderModalOpen && activeNote && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <form onSubmit={saveReminderConfig} className="card-surface p-6 w-full max-w-md space-y-3">
            <h3 className="font-semibold text-sm">Note Reminder: {activeNote.title}</h3>
            <label className="flex items-center gap-2 text-xs font-medium">
              <input type="checkbox" checked={remEnabled} onChange={(e) => setRemEnabled(e.target.checked)} />
              Enable Reminder for this note (OFF by default)
            </label>
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="block text-[11px] text-muted mb-1">Date</label>
                <input type="date" value={remDate} onChange={(e) => setRemDate(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg text-xs" />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Time</label>
                <input type="time" value={remTime} onChange={(e) => setRemTime(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg text-xs" />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Repeat Interval</label>
                <select value={remRepeatType} onChange={(e) => setRemRepeatType(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg text-xs">
                  <option value="none">One-time</option>
                  <option value="minutes">Every N minutes</option>
                  <option value="hours">Every N hours</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Interval Value</label>
                <input type="number" min={1} disabled={remRepeatType === "none"} value={remRepeatVal} onChange={(e) => setRemRepeatVal(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded-lg text-xs" />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Max Repeats</label>
                <input type="number" min={1} placeholder="Unlimited" value={remMaxCount} onChange={(e) => setRemMaxCount(e.target.value ? Number(e.target.value) : "")} className="w-full px-2.5 py-1.5 rounded-lg text-xs" />
              </div>
              <div>
                <label className="block text-[11px] text-muted mb-1">Snooze (min)</label>
                <input type="number" min={1} value={remSnooze} onChange={(e) => setRemSnooze(Number(e.target.value))} className="w-full px-2.5 py-1.5 rounded-lg text-xs" />
              </div>
              <div className="col-span-2">
                <label className="block text-[11px] text-muted mb-1">Notification Sound</label>
                <select value={remSound} onChange={(e) => setRemSound(e.target.value)} className="w-full px-2.5 py-1.5 rounded-lg text-xs">
                  <option value="chime">Chime</option>
                  <option value="bell">Bell</option>
                  <option value="soft">Soft</option>
                </select>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setReminderModalOpen(false)} className="px-4 py-2 rounded-xl btn-secondary text-xs">Cancel</button>
              <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-medium">Save Note Reminder</button>
            </div>
          </form>
        </div>
      )}

      {/* Version History Modal */}
      {historyOpen && activeNote && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <div className="card-surface p-6 w-full max-w-lg space-y-3 max-h-[80vh] overflow-y-auto">
            <div className="flex items-center justify-between">
              <h3 className="font-semibold text-sm">Version History: {activeNote.title}</h3>
              <button onClick={() => setHistoryOpen(false)} className="text-xs text-muted">Close</button>
            </div>
            {(!activeNote.version_history || activeNote.version_history.length === 0) ? (
              <p className="text-xs text-muted">No saved snapshots yet.</p>
            ) : (
              activeNote.version_history.map((snap, idx) => (
                <div key={idx} className="p-3 rounded-xl surface-sub space-y-1.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="font-medium">{snap.title}</span>
                    <span className="text-[10px] text-muted">{new Date(snap.saved_at).toLocaleString()}</span>
                  </div>
                  <p className="text-muted line-clamp-2">{snap.content}</p>
                  <button
                    onClick={async () => {
                      const restored = await apiFetch<NotepadNote>(`/notepad/notes/${activeNote.id}/restore-version`, {
                        method: "POST",
                        body: JSON.stringify({ index: idx }),
                      });
                      setActiveNote(restored);
                      setHistoryOpen(false);
                      await loadData();
                    }}
                    className="px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-[11px] flex items-center gap-1"
                  >
                    <RotateCcw className="w-3 h-3" /> Restore This Version
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
