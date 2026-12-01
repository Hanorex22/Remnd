"use client";

import React, { useState } from "react";
import {
  Plus,
  Search,
  Trash2,
  RotateCcw,
  Copy,
  Archive,
  Grid2X2,
  List as ListIcon,
  FolderPlus,
  Paperclip,
  RefreshCw,
} from "lucide-react";
import { apiFetch, getApiBase, getTokens } from "@/lib/api";
import { BulkActionBar, DeleteButton, EditButton, PendingDeleteTarget } from "@/components/DeleteSystem";
import type { Task, TaskCategory, TaskList } from "@/lib/types";

interface TasksViewProps {
  tasks: Task[];
  lists: TaskList[];
  categories: TaskCategory[];
  onRefresh: () => void;
  onRequestDelete: (target: PendingDeleteTarget) => void;
}

export function TasksView({ tasks, lists, categories, onRefresh, onRequestDelete }: TasksViewProps) {
  const [selectedListId, setSelectedListId] = useState<string>("all");
  const [selectedCategoryId, setSelectedCategoryId] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("active");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<"created_at" | "due_date" | "priority">("created_at");
  const [viewMode, setViewMode] = useState<"list" | "eisenhower" | "trash">("list");
  const [selectedTasks, setSelectedTasks] = useState<Record<string, boolean>>({});

  const [newListName, setNewListName] = useState("");
  const [isRepeatingList, setIsRepeatingList] = useState(false);
  const [newCatName, setNewCatName] = useState("");
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newTaskPriority, setNewTaskPriority] = useState<"low" | "medium" | "high" | "urgent">("medium");
  const [newTaskDue, setNewTaskDue] = useState("");
  const [editingTask, setEditingTask] = useState<Task | null>(null);
  const [subtaskInput, setSubtaskInput] = useState("");
  const [deletedTasks, setDeletedTasks] = useState<Task[]>([]);

  const loadTrash = async () => {
    const res = await apiFetch<{ items: Task[] }>("/tasks?include_deleted=true&page_size=200");
    setDeletedTasks(res.items.filter((t) => Boolean(t.deleted_at)));
    setViewMode("trash");
  };

  const handleCreateList = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newListName.trim()) return;
    await apiFetch("/lists", {
      method: "POST",
      body: JSON.stringify({
        name: newListName.trim(),
        is_repeating_checklist: isRepeatingList,
        repeat_pattern: isRepeatingList ? "daily" : null,
      }),
    });
    setNewListName("");
    setIsRepeatingList(false);
    onRefresh();
  };

  const handleCreateCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCatName.trim()) return;
    await apiFetch("/categories", {
      method: "POST",
      body: JSON.stringify({ name: newCatName.trim(), color: "#06b6d4" }),
    });
    setNewCatName("");
    onRefresh();
  };

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newTaskTitle.trim()) return;
    await apiFetch("/tasks", {
      method: "POST",
      body: JSON.stringify({
        title: newTaskTitle.trim(),
        list_id: selectedListId !== "all" ? selectedListId : null,
        category_id: selectedCategoryId !== "all" ? selectedCategoryId : null,
        priority: newTaskPriority,
        is_urgent: newTaskPriority === "urgent",
        is_important: newTaskPriority === "high" || newTaskPriority === "urgent",
        due_date: newTaskDue ? new Date(newTaskDue).toISOString() : null,
      }),
    });
    setNewTaskTitle("");
    onRefresh();
  };

  const updateTaskStatus = async (task: Task, status: Task["status"]) => {
    await apiFetch(`/tasks/${task.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    onRefresh();
  };

  const duplicateTask = async (taskId: string) => {
    await apiFetch(`/tasks/${taskId}/duplicate`, { method: "POST" });
    onRefresh();
  };

  const deleteTask = async (taskId: string) => {
    await apiFetch(`/tasks/${taskId}`, { method: "DELETE" });
    onRefresh();
  };

  const restoreTask = async (taskId: string) => {
    await apiFetch(`/tasks/${taskId}/restore`, { method: "POST" });
    await loadTrash();
    onRefresh();
  };

  const addSubtask = async (taskId: string) => {
    if (!subtaskInput.trim()) return;
    await apiFetch(`/tasks/${taskId}/subtasks`, {
      method: "POST",
      body: JSON.stringify({ title: subtaskInput.trim() }),
    });
    setSubtaskInput("");
    onRefresh();
  };

  const toggleSubtask = async (subId: string, done: boolean) => {
    await apiFetch(`/subtasks/${subId}`, {
      method: "PATCH",
      body: JSON.stringify({ is_completed: done }),
    });
    onRefresh();
  };

  const uploadAttachment = async (taskId: string, file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    const { access } = getTokens();
    await fetch(`${getApiBase()}/tasks/${taskId}/attachments`, {
      method: "POST",
      headers: access ? { Authorization: `Bearer ${access}` } : {},
      body: fd,
    });
    onRefresh();
  };

  const saveEdit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingTask) return;
    await apiFetch(`/tasks/${editingTask.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        title: editingTask.title,
        description: editingTask.description,
        notes: editingTask.notes,
        status: editingTask.status,
        priority: editingTask.priority,
        is_urgent: editingTask.is_urgent,
        is_important: editingTask.is_important,
        estimated_minutes: editingTask.estimated_minutes,
      }),
    });
    setEditingTask(null);
    onRefresh();
  };

  const filtered = tasks
    .filter((t) => (selectedListId === "all" ? true : t.list_id === selectedListId))
    .filter((t) => (selectedCategoryId === "all" ? true : t.category_id === selectedCategoryId))
    .filter((t) => {
      if (statusFilter === "active") return t.status !== "completed" && t.status !== "cancelled";
      if (statusFilter === "all") return true;
      return t.status === statusFilter;
    })
    .filter((t) =>
      search.trim()
        ? t.title.toLowerCase().includes(search.toLowerCase()) ||
          t.description.toLowerCase().includes(search.toLowerCase())
        : true
    )
    .sort((a, b) => {
      if (sortBy === "priority") {
        const w = { urgent: 0, high: 1, medium: 2, low: 3 };
        return w[a.priority] - w[b.priority];
      }
      if (sortBy === "due_date") {
        return (a.due_date || "9999").localeCompare(b.due_date || "9999");
      }
      return b.created_at.localeCompare(a.created_at);
    });

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Lists & Categories Sidebar */}
      <div className="lg:col-span-3 space-y-4">
        <div className="card-surface p-4 space-y-3">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">Unlimited Lists</h3>
            <span className="text-[11px] text-muted">{lists.length}</span>
          </div>
          <div className="space-y-1 max-h-64 overflow-y-auto">
            <button
              onClick={() => {
                setSelectedListId("all");
                setViewMode("list");
              }}
              className={`w-full text-left px-3 py-2 rounded-lg text-xs font-medium ${
                selectedListId === "all" && viewMode === "list" ? "bg-indigo-600 text-white" : "hover:btn-secondary"
              }`}
            >
              All Tasks ({tasks.length})
            </button>
            {lists.map((lst) => (
              <div key={lst.id} className="flex items-center gap-1">
                <button
                  onClick={() => {
                    setSelectedListId(lst.id);
                    setViewMode("list");
                  }}
                  className={`flex-1 text-left px-3 py-2 rounded-lg text-xs font-medium flex items-center justify-between ${
                    selectedListId === lst.id && viewMode === "list"
                      ? "bg-indigo-600 text-white"
                      : "hover:btn-secondary text-muted"
                  }`}
                >
                  <span className="truncate">{lst.name}</span>
                  {lst.is_repeating_checklist && <RefreshCw className="w-3 h-3 opacity-70" />}
                </button>
                {lst.is_repeating_checklist && (
                  <button
                    title="Reset repeating checklist"
                    onClick={async () => {
                      await apiFetch(`/lists/${lst.id}/reset-checklist`, { method: "POST" });
                      onRefresh();
                    }}
                    className="p-1.5 rounded-lg hover:btn-secondary text-muted"
                  >
                    <RotateCcw className="w-3 h-3" />
                  </button>
                )}
                <button
                  title="Archive list"
                  onClick={async () => {
                    await apiFetch(`/lists/${lst.id}`, {
                      method: "PATCH",
                      body: JSON.stringify({ is_archived: true }),
                    });
                    onRefresh();
                  }}
                  className="p-1.5 rounded-lg hover:btn-secondary text-muted"
                >
                  <Archive className="w-3 h-3" />
                </button>
                <DeleteButton
                  compact
                  title={`Delete list "${lst.name}"`}
                  onClick={() => onRequestDelete({ id: lst.id, item_type: "task_list", name: lst.name })}
                />
              </div>
            ))}
          </div>
          <form onSubmit={handleCreateList} className="space-y-2 pt-2 border-t border-theme">
            <input
              type="text"
              value={newListName}
              onChange={(e) => setNewListName(e.target.value)}
              placeholder="New list name..."
              className="w-full px-2.5 py-1.5 rounded-lg surface-sub text-xs"
            />
            <label className="flex items-center gap-2 text-[11px] text-muted">
              <input
                type="checkbox"
                checked={isRepeatingList}
                onChange={(e) => setIsRepeatingList(e.target.checked)}
              />
              Repeating checklist
            </label>
            <button type="submit" className="w-full py-1.5 rounded-lg btn-secondary  text-xs font-medium">
              + Create List
            </button>
          </form>
        </div>

        <div className="card-surface p-4 space-y-3">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-muted">Categories</h3>
          <div className="flex flex-wrap gap-1.5">
            <button
              onClick={() => setSelectedCategoryId("all")}
              className={`px-2.5 py-1 rounded-full text-[11px] ${
                selectedCategoryId === "all" ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
              }`}
            >
              All
            </button>
            {categories.map((c) => (
              <div key={c.id} className="inline-flex items-center gap-1 rounded-full">
                <button
                  onClick={() => setSelectedCategoryId(c.id)}
                  className={`px-2.5 py-1 rounded-full text-[11px] ${
                    selectedCategoryId === c.id ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
                  }`}
                >
                  {c.name}
                </button>
                {!c.is_default && (
                  <DeleteButton
                    compact
                    label=""
                    title={`Delete custom category "${c.name}"`}
                    onClick={() => onRequestDelete({ id: c.id, item_type: "task_category", name: c.name })}
                  />
                )}
              </div>
            ))}
          </div>
          <form onSubmit={handleCreateCategory} className="flex gap-1.5">
            <input
              type="text"
              value={newCatName}
              onChange={(e) => setNewCatName(e.target.value)}
              placeholder="Custom category..."
              className="flex-1 px-2.5 py-1.5 rounded-lg surface-sub text-xs"
            />
            <button type="submit" className="px-2.5 py-1.5 rounded-lg btn-secondary text-xs">
              <FolderPlus className="w-3.5 h-3.5" />
            </button>
          </form>
        </div>
      </div>

      {/* Main Tasks Area */}
      <div className="lg:col-span-9 space-y-4">
        <div className="card-surface p-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <button
              onClick={() => setViewMode("list")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 ${
                viewMode === "list" ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
              }`}
            >
              <ListIcon className="w-3.5 h-3.5" /> List
            </button>
            <button
              onClick={() => setViewMode("eisenhower")}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 ${
                viewMode === "eisenhower" ? "bg-indigo-600 text-white" : "btn-secondary text-muted"
              }`}
            >
              <Grid2X2 className="w-3.5 h-3.5" /> Eisenhower Matrix
            </button>
            <button
              onClick={loadTrash}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium flex items-center gap-1.5 ${
                viewMode === "trash" ? "bg-rose-600 text-white" : "btn-secondary text-muted"
              }`}
            >
              <Trash2 className="w-3.5 h-3.5" /> Trash / Restore
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-2.5" />
              <input
                type="text"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search tasks..."
                className="pl-8 pr-3 py-1.5 rounded-lg surface-sub text-xs"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="px-2.5 py-1.5 rounded-lg surface-sub text-xs"
            >
              <option value="active">Active</option>
              <option value="all">All Statuses</option>
              <option value="not_started">Not Started</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
              <option value="postponed">Postponed</option>
              <option value="cancelled">Cancelled</option>
            </select>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
              className="px-2.5 py-1.5 rounded-lg surface-sub text-xs"
            >
              <option value="created_at">Newest</option>
              <option value="due_date">Due Date</option>
              <option value="priority">Priority</option>
            </select>
          </div>
        </div>

        {/* Inline Task Creator */}
        {viewMode === "list" && (
          <form onSubmit={handleCreateTask} className="card-surface p-3 flex flex-wrap gap-2">
            <input
              type="text"
              value={newTaskTitle}
              onChange={(e) => setNewTaskTitle(e.target.value)}
              placeholder="Add a new task..."
              className="flex-1 min-w-[200px] px-3 py-2 rounded-xl surface-sub text-sm"
            />
            <select
              value={newTaskPriority}
              onChange={(e) => setNewTaskPriority(e.target.value as typeof newTaskPriority)}
              className="px-3 py-2 rounded-xl surface-sub text-xs"
            >
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
            <input
              type="datetime-local"
              value={newTaskDue}
              onChange={(e) => setNewTaskDue(e.target.value)}
              className="px-3 py-2 rounded-xl surface-sub text-xs"
            />
            <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5">
              <Plus className="w-4 h-4" /> Add Task
            </button>
          </form>
        )}

        {/* List View */}
        {viewMode === "list" && (
          <div className="space-y-2.5">
            <BulkActionBar
              totalCount={filtered.length}
              selectedCount={Object.values(selectedTasks).filter(Boolean).length}
              onSelectAll={() => {
                const next: Record<string, boolean> = {};
                filtered.forEach((t) => (next[t.id] = true));
                setSelectedTasks(next);
              }}
              onDeselectAll={() => setSelectedTasks({})}
              onDeleteSelected={() => {
                const bulk = filtered
                  .filter((t) => selectedTasks[t.id])
                  .map((t) => ({ id: t.id, item_type: "task", name: t.title }));
                onRequestDelete({
                  id: "bulk-tasks",
                  item_type: "task",
                  name: `${bulk.length} tasks`,
                  bulkItems: bulk,
                });
                setSelectedTasks({});
              }}
            />
            {filtered.length === 0 ? (
              <div className="card-surface p-10 text-center text-sm text-muted">No tasks match current filters.</div>
            ) : (
              filtered.map((task) => (
                <div key={task.id} className="card-surface p-4 space-y-2">
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-start gap-2.5 min-w-0 flex-1">
                      <input
                        type="checkbox"
                        title="Select for bulk delete"
                        checked={!!selectedTasks[task.id]}
                        onChange={(e) => setSelectedTasks({ ...selectedTasks, [task.id]: e.target.checked })}
                        className="mt-1 accent-rose-500 cursor-pointer"
                      />
                      <input
                        type="checkbox"
                        title="Mark task completed"
                        checked={task.status === "completed"}
                        onChange={() => updateTaskStatus(task, task.status === "completed" ? "not_started" : "completed")}
                        className="mt-1 w-4 h-4 accent-indigo-600 cursor-pointer"
                      />
                      <div className="min-w-0 flex-1">
                        <p className={`text-sm font-medium ${task.status === "completed" ? "line-through text-muted" : ""}`}>
                          {task.title}
                        </p>
                        {task.description && <p className="text-xs text-muted mt-0.5">{task.description}</p>}
                        <div className="flex flex-wrap items-center gap-2 mt-2">
                          <select
                            value={task.status}
                            onChange={(e) => updateTaskStatus(task, e.target.value as Task["status"])}
                            className="px-2 py-0.5 rounded-md btn-secondary text-[11px]"
                          >
                            <option value="not_started">Not Started</option>
                            <option value="in_progress">In Progress</option>
                            <option value="completed">Completed</option>
                            <option value="postponed">Postponed</option>
                            <option value="cancelled">Cancelled</option>
                          </select>
                          <span className="px-2 py-0.5 rounded-full text-[10px] bg-indigo-500/15 text-indigo-500 border border-indigo-500/30 uppercase">
                            {task.priority}
                          </span>
                          {task.due_date && (
                            <span className="text-[11px] text-muted">
                              Due: {new Date(task.due_date).toLocaleString([], { dateStyle: "short", timeStyle: "short" })}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      <label className="p-1.5 rounded-lg hover:btn-secondary text-muted cursor-pointer" title="Attach file">
                        <Paperclip className="w-3.5 h-3.5" />
                        <input
                          type="file"
                          className="hidden"
                          onChange={(e) => {
                            const f = e.target.files?.[0];
                            if (f) uploadAttachment(task.id, f);
                          }}
                        />
                      </label>
                      <button onClick={() => duplicateTask(task.id)} title="Duplicate" className="p-1.5 rounded-lg hover:btn-secondary text-muted">
                        <Copy className="w-3.5 h-3.5" />
                      </button>
                      <EditButton compact onClick={() => setEditingTask(task)} />
                      <DeleteButton
                        compact
                        title={`Delete task "${task.title}"`}
                        onClick={() => onRequestDelete({ id: task.id, item_type: "task", name: task.title })}
                      />
                    </div>
                  </div>

                  {task.subtasks && task.subtasks.length > 0 && (
                    <div className="pl-7 space-y-1 pt-1 border-t border-theme">
                      {task.subtasks.map((st) => (
                        <div key={st.id} className="flex items-center justify-between gap-2 text-xs">
                          <label className="flex items-center gap-2">
                            <input
                              type="checkbox"
                              checked={st.is_completed}
                              onChange={(e) => toggleSubtask(st.id, e.target.checked)}
                              className="accent-indigo-600"
                            />
                            <span className={st.is_completed ? "line-through text-muted" : ""}>{st.title}</span>
                          </label>
                          <DeleteButton
                            compact
                            label=""
                            title={`Delete subtask "${st.title}"`}
                            onClick={() => onRequestDelete({ id: st.id, item_type: "subtask", name: st.title })}
                          />
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        )}

        {/* Eisenhower Matrix View */}
        {viewMode === "eisenhower" && (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {[
              { key: "do_first", label: "Q1: Urgent & Important (Do First)", filter: (t: Task) => (t.is_urgent || t.priority === "urgent") && (t.is_important || t.priority === "high" || t.priority === "urgent"), accent: "border-rose-500/40" },
              { key: "schedule", label: "Q2: Important, Not Urgent (Schedule)", filter: (t: Task) => !(t.is_urgent || t.priority === "urgent") && (t.is_important || t.priority === "high"), accent: "border-indigo-500/40" },
              { key: "delegate", label: "Q3: Urgent, Not Important (Delegate)", filter: (t: Task) => (t.is_urgent || t.priority === "urgent") && !(t.is_important || t.priority === "high" || t.priority === "urgent"), accent: "border-amber-500/40" },
              { key: "eliminate", label: "Q4: Neither Urgent nor Important", filter: (t: Task) => !(t.is_urgent || t.priority === "urgent") && !(t.is_important || t.priority === "high"), accent: "border-theme" },
            ].map((quad) => {
              const items = filtered.filter((t) => t.status !== "completed" && quad.filter(t));
              return (
                <div key={quad.key} className={`card-surface p-4 border ${quad.accent}`}>
                  <h3 className="text-xs font-semibold mb-3">{quad.label}</h3>
                  <div className="space-y-2">
                    {items.length === 0 ? (
                      <p className="text-xs text-muted">Empty quadrant</p>
                    ) : (
                      items.map((t) => (
                        <div key={t.id} className="p-2.5 rounded-lg surface-sub flex items-center justify-between text-xs">
                          <span>{t.title}</span>
                          <button onClick={() => updateTaskStatus(t, "completed")} className="text-emerald-400">
                            Done
                          </button>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Trash / Restore View */}
        {viewMode === "trash" && (
          <div className="card-surface p-4 space-y-2">
            <h3 className="text-sm font-semibold mb-2">Deleted Tasks (Safe Soft-Delete)</h3>
            {deletedTasks.length === 0 ? (
              <p className="text-xs text-muted">Trash is empty.</p>
            ) : (
              deletedTasks.map((t) => (
                <div key={t.id} className="flex items-center justify-between p-2.5 rounded-xl surface-sub">
                  <span className="text-sm">{t.title}</span>
                  <button
                    onClick={() => restoreTask(t.id)}
                    className="px-3 py-1 rounded-lg bg-emerald-600/20 text-emerald-300 text-xs flex items-center gap-1"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Restore
                  </button>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Edit Task Modal */}
      {editingTask && (
        <div className="fixed inset-0 z-50 bg-black/60 flex items-center justify-center p-4">
          <form onSubmit={saveEdit} className="w-full max-w-lg card-surface p-6 space-y-3">
            <h3 className="font-semibold">Edit Task</h3>
            <input
              type="text"
              value={editingTask.title}
              onChange={(e) => setEditingTask({ ...editingTask, title: e.target.value })}
              className="w-full px-3 py-2 rounded-xl surface-sub text-sm"
            />
            <textarea
              rows={2}
              value={editingTask.description}
              onChange={(e) => setEditingTask({ ...editingTask, description: e.target.value })}
              placeholder="Description"
              className="w-full px-3 py-2 rounded-xl surface-sub text-sm"
            />
            <textarea
              rows={2}
              value={editingTask.notes}
              onChange={(e) => setEditingTask({ ...editingTask, notes: e.target.value })}
              placeholder="Notes"
              className="w-full px-3 py-2 rounded-xl surface-sub text-sm"
            />
            <div className="flex items-center gap-4 text-xs">
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={editingTask.is_urgent}
                  onChange={(e) => setEditingTask({ ...editingTask, is_urgent: e.target.checked })}
                />
                Urgent
              </label>
              <label className="flex items-center gap-1.5">
                <input
                  type="checkbox"
                  checked={editingTask.is_important}
                  onChange={(e) => setEditingTask({ ...editingTask, is_important: e.target.checked })}
                />
                Important
              </label>
            </div>
            <div className="pt-2 border-t border-theme space-y-2">
              <p className="text-xs font-medium text-muted">Add Subtask</p>
              <div className="flex gap-2">
                <input
                  type="text"
                  value={subtaskInput}
                  onChange={(e) => setSubtaskInput(e.target.value)}
                  placeholder="Subtask title..."
                  className="flex-1 px-3 py-1.5 rounded-lg surface-sub text-xs"
                />
                <button
                  type="button"
                  onClick={() => addSubtask(editingTask.id)}
                  className="px-3 py-1.5 rounded-lg btn-secondary text-xs"
                >
                  Add
                </button>
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setEditingTask(null)} className="px-4 py-2 rounded-xl btn-secondary text-xs">
                Close
              </button>
              <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-medium">
                Save Changes
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
