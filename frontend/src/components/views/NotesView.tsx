"use client";

import React, { useEffect, useState } from "react";
import { FileText, Plus, Pin, Trash2, Search } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { DeleteButton, PendingDeleteTarget } from "@/components/DeleteSystem";
import type { Note } from "@/lib/types";

interface NotesViewProps {
  onRequestDelete?: (target: PendingDeleteTarget) => void;
}

export function NotesView({ onRequestDelete }: NotesViewProps) {
  const [notes, setNotes] = useState<Note[]>([]);
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [tags, setTags] = useState("");
  const [search, setSearch] = useState("");

  const loadNotes = async () => {
    const q = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : "";
    const data = await apiFetch<Note[]>(`/notes${q}`);
    setNotes(data);
  };

  useEffect(() => {
    loadNotes().catch(() => undefined);
  }, []);

  const createNote = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!title.trim()) return;
    await apiFetch("/notes", {
      method: "POST",
      body: JSON.stringify({
        title: title.trim(),
        content,
        tags: tags.split(",").map((s) => s.trim()).filter(Boolean),
      }),
    });
    setTitle("");
    setContent("");
    setTags("");
    await loadNotes();
  };

  return (
    <div className="space-y-6">
      <form onSubmit={createNote} className="card-surface p-5 space-y-3">
        <div className="flex items-center gap-2">
          <FileText className="w-5 h-5 text-cyan-400" />
          <h2 className="font-semibold text-base">Notes & Saved Work</h2>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <input type="text" required value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Note title..." className="px-3 py-2 rounded-xl surface-sub text-sm" />
          <input type="text" value={tags} onChange={(e) => setTags(e.target.value)} placeholder="Tags (comma-separated, e.g. javascript, study)" className="px-3 py-2 rounded-xl surface-sub text-sm" />
        </div>
        <textarea rows={4} value={content} onChange={(e) => setContent(e.target.value)} placeholder="Write study notes, summaries, code snippets, or ideas..." className="w-full px-3 py-2 rounded-xl surface-sub text-sm" />
        <button type="submit" className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-medium flex items-center gap-1.5">
          <Plus className="w-4 h-4" /> Save Note
        </button>
      </form>

      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-muted absolute left-3 top-2.5" />
          <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search saved notes..." className="w-full pl-9 pr-3 py-2 rounded-xl surface-sub text-xs" />
        </div>
        <button onClick={loadNotes} className="px-4 py-2 rounded-xl btn-secondary text-xs">Search</button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
        {notes.map((n) => (
          <div key={n.id} className="card-surface p-4 flex flex-col justify-between space-y-3">
            <div>
              <div className="flex items-start justify-between gap-2">
                <h3 className="font-semibold text-sm">{n.title}</h3>
                <div className="flex gap-1">
                  <button
                    onClick={async () => {
                      await apiFetch(`/notes/${n.id}`, {
                        method: "PATCH",
                        body: JSON.stringify({ is_pinned: !n.is_pinned }),
                      });
                      await loadNotes();
                    }}
                    className={`p-1 rounded ${n.is_pinned ? "text-amber-400" : "text-muted"}`}
                  >
                    <Pin className="w-3.5 h-3.5" />
                  </button>
                  <DeleteButton
                    compact
                    title={`Delete note "${n.title}"`}
                    onClick={() => {
                      if (onRequestDelete) {
                        onRequestDelete({ id: n.id, item_type: "note", name: n.title });
                      } else {
                        apiFetch(`/notes/${n.id}`, { method: "DELETE" }).then(loadNotes);
                      }
                    }}
                  />
                </div>
              </div>
              <p className="text-xs text-muted mt-2 whitespace-pre-wrap">{n.content}</p>
            </div>
            <div className="flex flex-wrap gap-1 pt-2 border-t border-theme">
              {n.tags.map((t) => (
                <span key={t} className="px-2 py-0.5 rounded-full text-[10px] btn-secondary text-muted">#{t}</span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
