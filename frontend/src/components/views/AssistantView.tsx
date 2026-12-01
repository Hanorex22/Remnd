"use client";

import React, { useEffect, useState } from "react";
import { Bot, Send, CheckCircle2, ShieldAlert } from "lucide-react";
import { apiFetch } from "@/lib/api";

interface AssistantViewProps {
  onRefresh: () => void;
}

interface ChatMsg {
  id: string;
  role: string;
  content: string;
  actions_taken?: Array<Record<string, unknown>>;
  pending_confirmation?: { action_id: string; kind: string; message: string; count: number } | null;
}

const SAMPLE_COMMANDS = [
  "Add a reminder to study Python at 6 PM",
  "Remind me every 30 minutes to complete my assignment",
  "Show today's pending activities",
  "What should I study tomorrow?",
  "Break this project into 10 tasks",
  "Show my weekly progress",
  "Create a seven-day revision plan",
  "What did I complete yesterday?",
];

export function AssistantView({ onRefresh }: AssistantViewProps) {
  const [messages, setMessages] = useState<ChatMsg[]>([]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);

  const loadHistory = async () => {
    const data = await apiFetch<ChatMsg[]>("/assistant/history?session_id=default");
    setMessages(data);
  };

  useEffect(() => {
    loadHistory().catch(() => undefined);
  }, []);

  const sendMessage = async (text: string, confirmActionId?: string) => {
    if (!text.trim() && !confirmActionId) return;
    setSending(true);
    try {
      await apiFetch("/assistant/chat", {
        method: "POST",
        body: JSON.stringify({
          session_id: "default",
          message: text || "Confirm action",
          confirm_action_id: confirmActionId || null,
        }),
      });
      setInput("");
      await loadHistory();
      onRefresh();
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="card-surface p-6 flex flex-col h-[calc(100vh-11rem)]">
      <div className="flex items-center justify-between pb-4 border-b border-theme">
        <div className="flex items-center gap-2.5">
          <Bot className="w-5 h-5 text-indigo-400" />
          <div>
            <h2 className="font-semibold text-base">AI Personal Assistant</h2>
            <p className="text-xs text-muted">Natural language scheduling, study queries & confirmation-gated bulk actions</p>
          </div>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5 py-3 border-b border-theme">
        {SAMPLE_COMMANDS.map((cmd) => (
          <button
            key={cmd}
            onClick={() => sendMessage(cmd)}
            className="px-2.5 py-1 rounded-full btn-secondary hover:bg-indigo-600/30 text-[11px] text-muted transition"
          >
            {cmd}
          </button>
        ))}
      </div>

      <div className="flex-1 overflow-y-auto py-4 space-y-3 pr-1">
        {messages.length === 0 && (
          <div className="text-center py-12 text-sm text-muted">
            Ask me anything about your tasks, reminders, study plans, or work history!
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div
              className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm whitespace-pre-wrap ${
                m.role === "user"
                  ? "bg-indigo-600 text-white"
                  : "surface-sub "
              }`}
            >
              {m.content}
              {m.actions_taken && m.actions_taken.length > 0 && (
                <div className="mt-2 pt-2 border-t border-theme flex flex-wrap gap-1.5">
                  {m.actions_taken.map((a, idx) => (
                    <span key={idx} className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-950 text-emerald-300 flex items-center gap-1">
                      <CheckCircle2 className="w-3 h-3" /> {String(a.type)}
                    </span>
                  ))}
                </div>
              )}
              {m.pending_confirmation && (
                <div className="mt-3 p-3 rounded-xl bg-amber-950/60 border border-amber-500/40 space-y-2">
                  <p className="text-xs text-amber-200 flex items-center gap-1.5">
                    <ShieldAlert className="w-4 h-4" /> {m.pending_confirmation.message}
                  </p>
                  <button
                    onClick={() => sendMessage("Confirm", m.pending_confirmation!.action_id)}
                    className="px-3 py-1.5 rounded-lg bg-amber-500 text-slate-950 font-semibold text-xs"
                  >
                    Confirm & Execute ({m.pending_confirmation.count})
                  </button>
                </div>
              )}
            </div>
          </div>
        ))}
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
          placeholder="Type a command (e.g. 'Remind me tomorrow at 7 AM to revise Python')..."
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
    </div>
  );
}
