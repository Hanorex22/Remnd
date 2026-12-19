"use client";

import React, { useEffect, useState } from "react";
import {
  Bot,
  Send,
  CheckCircle2,
  ShieldAlert,
  Plus,
  Copy,
  RotateCcw,
  Search,
  History,
  Check,
} from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AssistantViewProps {
  onRefresh: () => void;
}

interface ChatMsg {
  id: string;
  session_id?: string;
  role: string;
  content: string;
  actions_taken?: Array<Record<string, unknown>>;
  pending_confirmation?: { action_id: string; kind: string; message: string; count: number } | null;
}

interface SessionSummary {
  session_id: string;
  preview: string;
  updated_at: string;
  message_count: number;
}

interface ActionHistoryEntry {
  id: string;
  session_id: string;
  action: Record<string, unknown>;
  created_at: string;
}

const SAMPLE_COMMANDS = [
  "What should I complete today?",
  "Create my daily schedule.",
  "Summarize yesterday's work.",
  "What tasks are overdue?",
  "Recommend resources for today's study topics.",
  "Help me organize my pending work.",
  "Remind me tomorrow at 10 AM to study React",
  "Summarize my notes about Python",
];

export function AssistantView({ onRefresh }: AssistantViewProps) {
  const [sessionId, setSessionId] = useState("default");
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [searchQuery, setSearchQuery] = useState("");
  const [sending, setSending] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [lastFailedText, setLastFailedText] = useState("");
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [showActionsLog, setShowActionsLog] = useState(false);
  const [actionHistory, setActionHistory] = useState<ActionHistoryEntry[]>([]);
  const [dismissedConfIds, setDismissedConfIds] = useState<Record<string, boolean>>({});
  const [mobileSessionsOpen, setMobileSessionsOpen] = useState(false);

  const loadSessions = async () => {
    const s = await apiFetch<SessionSummary[]>("/assistant/sessions");
    setSessions(s);
  };

  const loadHistory = async (sid = sessionId, q = searchQuery) => {
    const params = new URLSearchParams({ session_id: sid });
    if (q.trim()) params.set("search", q.trim());
    const data = await apiFetch<ChatMsg[]>(`/assistant/history?${params.toString()}`);
    setMessages(data);
  };

  const loadActions = async () => {
    const acts = await apiFetch<ActionHistoryEntry[]>("/assistant/actions");
    setActionHistory(acts);
  };

  useEffect(() => {
    loadSessions().catch(() => undefined);
    loadHistory(sessionId, "").catch(() => undefined);
  }, [sessionId]);

  const sendMessage = async (text: string, confirmActionId?: string) => {
    if (!text.trim() && !confirmActionId) return;
    setSending(true);
    setErrorMsg("");
    setLastFailedText("");
    try {
      await apiFetch("/assistant/chat", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          message: text || "Confirm action",
          confirm_action_id: confirmActionId || null,
        }),
      });
      if (!confirmActionId) setInput("");
      await Promise.all([loadHistory(sessionId, ""), loadSessions()]);
      onRefresh();
    } catch {
      setErrorMsg("Failed to reach AI Assistant. Your existing LifeOS data is safe.");
      if (!confirmActionId) setLastFailedText(text);
    } finally {
      setSending(false);
    }
  };

  const regenerateLast = async () => {
    setSending(true);
    setErrorMsg("");
    try {
      await apiFetch(`/assistant/regenerate?session_id=${encodeURIComponent(sessionId)}`, { method: "POST" });
      await loadHistory(sessionId, "");
      onRefresh();
    } catch {
      setErrorMsg("Could not regenerate response.");
    } finally {
      setSending(false);
    }
  };

  const startNewConversation = () => {
    const nextId = `conv-${Date.now()}`;
    setSessionId(nextId);
    setSearchQuery("");
    setMessages([]);
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3 lg:gap-4 h-[calc(100dvh-10.5rem)] md:h-[calc(100dvh-7.5rem)]">
      {/* Left Sidebar: Sessions & Search (toggleable on mobile/tablet) */}
      <div
        className={`lg:col-span-3 card-surface p-3 flex flex-col gap-2.5 overflow-hidden ${
          mobileSessionsOpen ? "flex" : "hidden lg:flex"
        }`}
      >
        <button
          onClick={startNewConversation}
          className="w-full py-2 px-3 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center justify-center gap-1.5"
        >
          <Plus className="w-4 h-4" /> New Conversation
        </button>
        <div className="relative">
          <Search className="w-3.5 h-3.5 text-muted absolute left-2.5 top-2" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && loadHistory(sessionId, searchQuery)}
            placeholder="Search conversations..."
            className="w-full pl-8 pr-2.5 py-1.5 rounded-lg text-xs"
          />
        </div>
        <div className="flex-1 overflow-y-auto space-y-1">
          <button
            onClick={() => {
              setSessionId("default");
              setSearchQuery("");
              setMobileSessionsOpen(false);
            }}
            className={`w-full text-left px-2.5 py-2 rounded-lg text-xs truncate ${
              sessionId === "default" ? "bg-indigo-600 text-white" : "surface-sub"
            }`}
          >
            Default Assistant
          </button>
          {sessions
            .filter((s) => s.session_id !== "default")
            .map((s) => (
              <button
                key={s.session_id}
                onClick={() => {
                  setSessionId(s.session_id);
                  setSearchQuery("");
                  setMobileSessionsOpen(false);
                }}
                className={`w-full text-left px-2.5 py-2 rounded-lg text-xs truncate ${
                  sessionId === s.session_id ? "bg-indigo-600 text-white" : "surface-sub"
                }`}
              >
                <p className="font-medium truncate">{s.preview || s.session_id}</p>
                <p className="text-[10px] opacity-75">{s.message_count} messages</p>
              </button>
            ))}
        </div>
        <button
          onClick={() => {
            setShowActionsLog(!showActionsLog);
            setMobileSessionsOpen(false);
            if (!showActionsLog) loadActions().catch(() => undefined);
          }}
          className="w-full py-1.5 px-2.5 rounded-lg btn-secondary text-xs flex items-center justify-center gap-1.5"
        >
          <History className="w-3.5 h-3.5" /> {showActionsLog ? "Back to Chat" : "AI Action History"}
        </button>
      </div>

      {/* Main Chat / Action History Area */}
      <div className={`lg:col-span-9 card-surface p-3 sm:p-5 flex flex-col overflow-hidden min-w-0 ${mobileSessionsOpen ? "hidden lg:flex" : "flex"}`}>
        <div className="flex items-center justify-between gap-2 pb-3 border-b border-theme">
          <div className="flex items-center gap-2 min-w-0">
            <Bot className="w-5 h-5 text-indigo-400 shrink-0" />
            <div className="min-w-0">
              <h2 className="font-semibold text-sm sm:text-base truncate">AI Personal Assistant</h2>
              <p className="hidden sm:block text-xs text-muted truncate">Context-aware LifeOS planner with confirmation-gated actions</p>
            </div>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            <button
              onClick={() => setMobileSessionsOpen(!mobileSessionsOpen)}
              className="lg:hidden px-2.5 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1"
            >
              <History className="w-3.5 h-3.5" /> Chats
            </button>
            {messages.some((m) => m.role === "assistant") && !showActionsLog && (
              <button
                onClick={regenerateLast}
                disabled={sending}
                className="px-2.5 py-1.5 rounded-lg btn-secondary text-xs flex items-center gap-1"
              >
                <RotateCcw className="w-3.5 h-3.5" /> <span className="hidden sm:inline">Regenerate</span>
              </button>
            )}
          </div>
        </div>

        {showActionsLog ? (
          <div className="flex-1 overflow-y-auto py-4 space-y-2">
            <h3 className="text-xs font-semibold uppercase text-muted">Recent AI Action History</h3>
            {actionHistory.length === 0 ? (
              <p className="text-xs text-muted py-8 text-center">No AI actions executed yet.</p>
            ) : (
              actionHistory.map((item, idx) => (
                <div key={`${item.id}-${idx}`} className="p-3 rounded-xl surface-sub flex items-center justify-between text-xs">
                  <div>
                    <span className="font-semibold">{String(item.action.type)}</span>
                    {item.action.title ? <span className="text-muted"> • {String(item.action.title)}</span> : null}
                    {item.action.count ? <span className="text-muted"> • {String(item.action.count)} item(s)</span> : null}
                  </div>
                  <span className="text-[11px] text-muted">{new Date(item.created_at).toLocaleString()}</span>
                </div>
              ))
            )}
          </div>
        ) : (
          <>
            <div className="flex flex-nowrap sm:flex-wrap gap-1.5 py-2.5 border-b border-theme overflow-x-auto no-scrollbar">
              {SAMPLE_COMMANDS.map((cmd) => (
                <button
                  key={cmd}
                  onClick={() => sendMessage(cmd)}
                  className="px-2.5 py-1 rounded-full btn-secondary hover:bg-indigo-600/30 text-[11px] text-muted transition whitespace-nowrap shrink-0"
                >
                  {cmd}
                </button>
              ))}
            </div>

            <div className="flex-1 overflow-y-auto py-4 space-y-3 pr-1">
              {messages.length === 0 && (
                <div className="text-center py-12 text-sm text-muted">
                  Ask me anything about your tasks, reminders, study plans, notes, or work history!
                </div>
              )}
              {messages.map((m) => (
                <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
                  <div
                    className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${
                      m.role === "user" ? "bg-indigo-600 text-white" : "surface-sub"
                    }`}
                  >
                    {m.content}
                    {m.role === "assistant" && (
                      <div className="mt-2 flex items-center gap-2">
                        <button
                          onClick={() => {
                            navigator.clipboard?.writeText(m.content);
                            setCopiedId(m.id);
                            setTimeout(() => setCopiedId(null), 1500);
                          }}
                          className="text-[10px] text-muted hover:text-indigo-400 flex items-center gap-1"
                        >
                          {copiedId === m.id ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                          {copiedId === m.id ? "Copied" : "Copy"}
                        </button>
                      </div>
                    )}
                    {m.actions_taken && m.actions_taken.length > 0 && (
                      <div className="mt-2 pt-2 border-t border-theme flex flex-wrap gap-1.5">
                        {m.actions_taken.map((a, idx) => (
                          <span key={idx} className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 flex items-center gap-1">
                            <CheckCircle2 className="w-3 h-3" /> {String(a.type)}
                          </span>
                        ))}
                      </div>
                    )}
                    {m.pending_confirmation && !dismissedConfIds[m.pending_confirmation.action_id] && (
                      <div className="mt-3 p-3 rounded-xl bg-amber-950/60 border border-amber-500/40 space-y-2">
                        <p className="text-xs text-amber-200 flex items-center gap-1.5">
                          <ShieldAlert className="w-4 h-4" /> {m.pending_confirmation.message}
                        </p>
                        <div className="flex gap-2">
                          <button
                            onClick={() => sendMessage("Confirm", m.pending_confirmation!.action_id)}
                            className="px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-semibold text-xs"
                          >
                            Confirm ({m.pending_confirmation.count})
                          </button>
                          <button
                            onClick={() =>
                              setDismissedConfIds((prev) => ({ ...prev, [m.pending_confirmation!.action_id]: true }))
                            }
                            className="px-3 py-1.5 rounded-lg btn-secondary text-xs"
                          >
                            Cancel
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                </div>
              ))}
              {sending && <div className="text-xs text-muted italic">Thinking...</div>}
              {errorMsg && (
                <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/40 text-xs text-rose-400 flex items-center justify-between">
                  <span>{errorMsg}</span>
                  {lastFailedText && (
                    <button onClick={() => sendMessage(lastFailedText)} className="px-2.5 py-1 rounded bg-rose-600 text-white">
                      Retry
                    </button>
                  )}
                </div>
              )}
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                sendMessage(input);
              }}
              className="pt-3 border-t border-theme flex gap-2"
            >
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder="Type a command (e.g. 'Remind me tomorrow at 10 AM to study React')..."
                className="flex-1 px-4 py-2.5 rounded-xl surface-sub text-sm focus:outline-none focus:border-indigo-500"
              />
              <button
                type="submit"
                disabled={sending}
                className="px-4 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium flex items-center gap-1.5"
              >
                <Send className="w-4 h-4" /> Send
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
