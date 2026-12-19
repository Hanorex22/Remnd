"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Home,
  Sun,
  BookOpen,
  CheckSquare,
  Bell,
  Calendar,
  Flame,
  Timer,
  FileText,
  FileEdit,
  History,
  BarChart3,
  Bot,
  Settings,
  Plus,
  Search,
  PanelLeftClose,
  PanelLeftOpen,
  Moon,
  LogOut,
  Wifi,
  WifiOff,
  Menu,
  X,
  Sparkles,
} from "lucide-react";
import { apiFetch, clearTokens, flushOfflineQueue, getOfflineQueue, getTokens } from "@/lib/api";
import { registerServiceWorkerAndPush, showBrowserNotification } from "@/lib/notifications";
import type {
  NotificationLog,
  Reminder,
  StudyPlan,
  Task,
  TaskCategory,
  TaskList,
  User,
  UserSettings,
} from "@/lib/types";
import { AuthScreen } from "./AuthScreen";
import { QuickAddModal } from "./QuickAddModal";
import { NotificationCenter } from "./NotificationCenter";
import { ConfirmDeleteModal, PendingDeleteTarget, UndoToast } from "./DeleteSystem";
import { DashboardView } from "./views/DashboardView";
import { MyDayView } from "./views/MyDayView";
import { StudyPlannerView } from "./views/StudyPlannerView";
import { TasksView } from "./views/TasksView";
import { RemindersView } from "./views/RemindersView";
import { CalendarView } from "./views/CalendarView";
import { HabitsGoalsView } from "./views/HabitsGoalsView";
import { FocusView } from "./views/FocusView";
import { NotesView } from "./views/NotesView";
import { NotepadView } from "./views/NotepadView";
import { WorkHistoryView } from "./views/WorkHistoryView";
import { ReportsView } from "./views/ReportsView";
import { AssistantView } from "./views/AssistantView";
import { SettingsView } from "./views/SettingsView";

const NAV_ITEMS = [
  { id: "dashboard", label: "Home / Dashboard", icon: Home },
  { id: "my-day", label: "My Day", icon: Sun },
  { id: "study", label: "Study Planner", icon: BookOpen },
  { id: "tasks", label: "To-Do Lists", icon: CheckSquare },
  { id: "reminders", label: "Reminders", icon: Bell },
  { id: "calendar", label: "Calendar", icon: Calendar },
  { id: "habits", label: "Habits & Goals", icon: Flame },
  { id: "focus", label: "Focus Mode", icon: Timer },
  { id: "notepad", label: "Notepad", icon: FileEdit },
  { id: "notes", label: "Notes & Saved Work", icon: FileText },
  { id: "history", label: "Work History", icon: History },
  { id: "reports", label: "Reports & Analytics", icon: BarChart3 },
  { id: "assistant", label: "AI Personal Assistant", icon: Bot },
  { id: "settings", label: "Settings", icon: Settings },
] as const;

export function LifeOSApp() {
  const [user, setUser] = useState<User | null>(null);
  const [userSettings, setUserSettings] = useState<UserSettings | null>(null);
  const [booting, setBooting] = useState(true);
  const [activeView, setActiveView] = useState<string>("dashboard");
  const [collapsed, setCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [tasks, setTasks] = useState<Task[]>([]);
  const [lists, setLists] = useState<TaskList[]>([]);
  const [categories, setCategories] = useState<TaskCategory[]>([]);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [studyPlans, setStudyPlans] = useState<StudyPlan[]>([]);
  const [notificationLogs, setNotificationLogs] = useState<NotificationLog[]>([]);
  const [lastSeenNotifId, setLastSeenNotifId] = useState<string | null>(null);

  const [quickAddOpen, setQuickAddOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState<{
    tasks: Array<{ id: string; title: string }>;
    notes: Array<{ id: string; title: string }>;
    study_topics: Array<{ id: string; title: string }>;
    work_history: Array<{ id: string; task_name: string }>;
  } | null>(null);

  const [online, setOnline] = useState(true);
  const [queuedCount, setQueuedCount] = useState(0);
  const [permissionStatus, setPermissionStatus] = useState<string>("default");
  const [deleteTarget, setDeleteTarget] = useState<PendingDeleteTarget | null>(null);
  const [undoItems, setUndoItems] = useState<Array<{ id: string; item_type: string; name: string }> | null>(null);

  const loadWorkspaceData = useCallback(async () => {
    const [uset, tRes, lRes, cRes, rRes, sRes, nRes] = await Promise.all([
      apiFetch<UserSettings>("/settings"),
      apiFetch<{ items: Task[] }>("/tasks?page_size=200"),
      apiFetch<TaskList[]>("/lists"),
      apiFetch<TaskCategory[]>("/categories"),
      apiFetch<Reminder[]>("/reminders"),
      apiFetch<StudyPlan[]>("/study/plans"),
      apiFetch<NotificationLog[]>("/notifications/logs?limit=50"),
    ]);
    setUserSettings(uset);
    setTasks(tRes.items);
    setLists(lRes);
    setCategories(cRes);
    setReminders(rRes);
    setStudyPlans(sRes);
    setNotificationLogs(nRes);

    // Apply light/dark theme and persist to localStorage to prevent load flash
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("light", uset.theme === "light");
      document.documentElement.classList.toggle("dark", uset.theme !== "light");
      try {
        localStorage.setItem("lifeos_theme", uset.theme === "light" ? "light" : "dark");
      } catch {}
    }

    if (nRes.length > 0 && !nRes[0].is_read && nRes[0].id !== lastSeenNotifId) {
      if (lastSeenNotifId !== null) {
        showBrowserNotification(nRes[0].title, nRes[0].body, uset.notification_sound);
      }
      setLastSeenNotifId(nRes[0].id);
    }
  }, [lastSeenNotifId]);

  useEffect(() => {
    const { access } = getTokens();
    if (!access) {
      setBooting(false);
      return;
    }
    apiFetch<User>("/auth/me")
      .then(async (u) => {
        setUser(u);
        await loadWorkspaceData();
      })
      .catch(() => clearTokens())
      .finally(() => setBooting(false));
  }, []);

  useEffect(() => {
    if (!user) return;
    registerServiceWorkerAndPush().then((res) => setPermissionStatus(res.permission)).catch(() => undefined);

    const handleOnline = async () => {
      setOnline(true);
      await flushOfflineQueue();
      setQueuedCount(getOfflineQueue().length);
      await loadWorkspaceData();
    };
    const handleOffline = () => {
      setOnline(false);
      setQueuedCount(getOfflineQueue().length);
    };

    setOnline(typeof navigator !== "undefined" ? navigator.onLine : true);
    setQueuedCount(getOfflineQueue().length);
    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    // Background polling for server-scheduled notifications & multi-device sync
    const interval = setInterval(async () => {
      if (navigator.onLine) {
        await apiFetch("/reminders/process-due", { method: "POST" }).catch(() => undefined);
        await loadWorkspaceData().catch(() => undefined);
      }
    }, 20000);

    return () => {
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);
      clearInterval(interval);
    };
  }, [user, loadWorkspaceData]);

  // Auto-collapse sidebar on tablet portrait/landscape (768px-1023px) for optimal space
  useEffect(() => {
    const syncSidebarForViewport = () => {
      const w = window.innerWidth;
      if (w >= 768 && w < 1024) {
        setCollapsed(true);
      } else if (w >= 1280) {
        setCollapsed(false);
      }
    };
    syncSidebarForViewport();
    window.addEventListener("resize", syncSidebarForViewport);
    return () => window.removeEventListener("resize", syncSidebarForViewport);
  }, []);

  // Close overlays cleanly on Android/browser Escape key
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setMobileMenuOpen(false);
        setNotifOpen(false);
        setQuickAddOpen(false);
        setSearchResults(null);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const toggleTheme = async () => {
    if (!userSettings) return;
    const next = userSettings.theme === "dark" ? "light" : "dark";
    setUserSettings({ ...userSettings, theme: next });
    if (typeof document !== "undefined") {
      document.documentElement.classList.toggle("light", next === "light");
      document.documentElement.classList.toggle("dark", next !== "light");
      try {
        localStorage.setItem("lifeos_theme", next);
      } catch {}
    }
    await apiFetch("/settings", { method: "PATCH", body: JSON.stringify({ theme: next }) });
  };

  const runSmartSearch = async (q: string) => {
    setSearchQuery(q);
    if (q.trim().length < 2) {
      setSearchResults(null);
      return;
    }
    const res = await apiFetch<NonNullable<typeof searchResults>>(`/search?q=${encodeURIComponent(q.trim())}`);
    setSearchResults(res);
  };

  const executeConfirmedDelete = async ({ deleteHistory }: { deleteHistory: boolean }) => {
    if (!deleteTarget) return;
    if (deleteTarget.bulkItems && deleteTarget.bulkItems.length > 0) {
      const res = await apiFetch<{ deleted: Array<{ id: string; item_type: string; name: string }> }>(
        "/recycle-bin/bulk-delete",
        {
          method: "POST",
          body: JSON.stringify({
            items: deleteTarget.bulkItems.map((i) => ({ id: i.id, item_type: i.item_type })),
            delete_history: deleteHistory,
          }),
        }
      );
      setUndoItems(res.deleted);
    } else if (deleteTarget.item_type === "study_plan") {
      await apiFetch(`/study/plans/${deleteTarget.id}?delete_history=${deleteHistory}`, { method: "DELETE" });
      if (!deleteHistory) {
        setUndoItems([{ id: deleteTarget.id, item_type: "study_plan", name: deleteTarget.name }]);
      }
    } else if (deleteTarget.item_type === "task_category") {
      await apiFetch(`/categories/${deleteTarget.id}`, { method: "DELETE" });
    } else if (deleteTarget.item_type === "subtask") {
      await apiFetch(`/subtasks/${deleteTarget.id}`, { method: "DELETE" });
    } else {
      const res = await apiFetch<{ deleted: Array<{ id: string; item_type: string; name: string }> }>(
        "/recycle-bin/bulk-delete",
        {
          method: "POST",
          body: JSON.stringify({
            items: [{ id: deleteTarget.id, item_type: deleteTarget.item_type }],
          }),
        }
      );
      setUndoItems(res.deleted);
    }
    setDeleteTarget(null);
    await loadWorkspaceData();
  };

  const handleUndoDelete = async () => {
    if (!undoItems || undoItems.length === 0) return;
    await apiFetch("/recycle-bin/restore", {
      method: "POST",
      body: JSON.stringify({ items: undoItems.map((i) => ({ id: i.id, item_type: i.item_type })) }),
    });
    setUndoItems(null);
    await loadWorkspaceData();
  };

  if (booting) {
    return (
      <div className="min-h-screen flex items-center justify-center text-sm text-slate-400">
        Loading LifeOS...
      </div>
    );
  }

  if (!user) {
    return (
      <AuthScreen
        onAuthenticated={async (u) => {
          setUser(u);
          await loadWorkspaceData();
        }}
      />
    );
  }

  const unreadCount = notificationLogs.filter((n) => !n.is_read).length;

  return (
    <div className="min-h-screen-dvh flex max-w-full overflow-x-hidden">
      {/* Desktop & Tablet Sidebar */}
      <aside
        className={`hidden md:flex flex-col sidebar-surface transition-all duration-200 sticky top-0 h-screen-dvh ${
          collapsed ? "w-20" : "w-64"
        } shrink-0`}
      >
        <div className="p-4 flex items-center justify-between border-b border-theme">
          {!collapsed && (
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-400 flex items-center justify-center text-white">
                <Sparkles className="w-4 h-4" />
              </div>
              <span className="font-bold tracking-tight">LifeOS</span>
            </div>
          )}
          <button
            onClick={() => setCollapsed(!collapsed)}
            className="p-1.5 rounded-lg btn-secondary border-0"
            title="Toggle Sidebar"
          >
            {collapsed ? <PanelLeftOpen className="w-4 h-4" /> : <PanelLeftClose className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 p-2.5 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeView === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveView(item.id)}
                title={item.label}
                className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-xs font-medium transition ${
                  active
                    ? "bg-indigo-600 text-white shadow-md shadow-indigo-600/25"
                    : "text-muted hover:bg-[var(--bg-muted)]"
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                {!collapsed && <span className="truncate">{item.label}</span>}
              </button>
            );
          })}
        </nav>

        <div className="p-3 border-t border-theme">
          <button
            onClick={() => {
              clearTokens();
              setUser(null);
            }}
            className="w-full flex items-center gap-3 px-3 py-2 rounded-xl text-xs text-muted hover:text-rose-500 hover:bg-[var(--bg-muted)]"
          >
            <LogOut className="w-4 h-4 shrink-0" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </aside>

      {/* Mobile Full Navigation Drawer ("More" & Hamburger) */}
      {mobileMenuOpen && (
        <div
          className="fixed inset-0 z-50 md:hidden bg-black/60 backdrop-blur-xs flex"
          onClick={() => setMobileMenuOpen(false)}
        >
          <div
            className="w-[min(18rem,85vw)] drawer-surface h-full pt-safe pb-safe flex flex-col border-r"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="p-4 flex items-center justify-between border-b border-theme">
              <div className="flex items-center gap-2">
                <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-500 to-cyan-400 flex items-center justify-center text-white">
                  <Sparkles className="w-3.5 h-3.5" />
                </div>
                <span className="font-bold">LifeOS</span>
              </div>
              <button
                onClick={() => setMobileMenuOpen(false)}
                aria-label="Close navigation menu"
                className="p-2 rounded-lg btn-secondary border-0 touch-target flex items-center justify-center"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto p-3 space-y-1">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    onClick={() => {
                      setActiveView(item.id);
                      setMobileMenuOpen(false);
                    }}
                    className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm font-medium touch-target ${
                      activeView === item.id ? "bg-indigo-600 text-white" : "text-muted hover:bg-[var(--bg-muted)]"
                    }`}
                  >
                    <Icon className="w-4 h-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
            <div className="p-3 border-t border-theme">
              <button
                onClick={() => {
                  clearTokens();
                  setUser(null);
                  setMobileMenuOpen(false);
                }}
                className="w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-sm text-rose-500 hover:bg-[var(--bg-muted)] touch-target"
              >
                <LogOut className="w-4 h-4 shrink-0" />
                Sign Out
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 max-w-full">
        {/* Top Bar */}
        <header className="min-h-14 sm:h-16 pt-safe px-3 sm:px-4 md:px-6 topbar-surface flex items-center justify-between gap-2 sm:gap-3 sticky top-0 z-30 backdrop-blur-md">
          <div className="flex items-center gap-2 sm:gap-3 flex-1 min-w-0 max-w-xl">
            <button
              onClick={() => setMobileMenuOpen(true)}
              aria-label="Open navigation menu"
              className="md:hidden p-2 rounded-lg btn-secondary touch-target flex items-center justify-center shrink-0"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="relative flex-1 min-w-0">
              <Search className="w-4 h-4 text-muted absolute left-2.5 sm:left-3 top-2.5 pointer-events-none" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => runSmartSearch(e.target.value)}
                placeholder="Search tasks, notes, study..."
                className="w-full pl-8 sm:pl-9 pr-2.5 py-2 rounded-xl text-xs"
              />
              {searchResults && (
                <div className="absolute left-0 right-0 top-11 card-surface p-3 shadow-2xl z-40 max-h-80 overflow-y-auto space-y-2 text-xs">
                  <div className="flex justify-between items-center text-muted">
                    <span>Search Results</span>
                    <button onClick={() => setSearchResults(null)}>Close</button>
                  </div>
                  {searchResults.tasks.map((t) => (
                    <div key={t.id} onClick={() => { setActiveView("tasks"); setSearchResults(null); }} className="p-2 rounded hover:bg-[var(--bg-muted)] cursor-pointer">
                      [Task] {t.title}
                    </div>
                  ))}
                  {searchResults.study_topics.map((s) => (
                    <div key={s.id} onClick={() => { setActiveView("study"); setSearchResults(null); }} className="p-2 rounded hover:bg-[var(--bg-muted)] cursor-pointer">
                      [Study] {s.title}
                    </div>
                  ))}
                  {searchResults.notes.map((n) => (
                    <div key={n.id} onClick={() => { setActiveView("notes"); setSearchResults(null); }} className="p-2 rounded hover:bg-[var(--bg-muted)] cursor-pointer">
                      [Note] {n.title}
                    </div>
                  ))}
                  {searchResults.work_history.map((w) => (
                    <div key={w.id} onClick={() => { setActiveView("history"); setSearchResults(null); }} className="p-2 rounded hover:bg-[var(--bg-muted)] cursor-pointer">
                      [History] {w.task_name}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span
              title={online ? "Online & Synced" : `Offline (${queuedCount} queued)`}
              className={`px-2.5 py-1.5 rounded-lg text-[11px] flex items-center gap-1 ${
                online ? "bg-emerald-500/15 text-emerald-500" : "bg-amber-500/15 text-amber-500"
              }`}
            >
              {online ? <Wifi className="w-3.5 h-3.5" /> : <WifiOff className="w-3.5 h-3.5" />}
              <span className="hidden sm:inline">{online ? "Synced" : `Offline (${queuedCount})`}</span>
            </span>

            <button
              onClick={toggleTheme}
              title="Toggle Light / Dark Theme"
              className="p-2 rounded-xl btn-secondary"
            >
              {userSettings?.theme === "light" ? <Moon className="w-4 h-4" /> : <Sun className="w-4 h-4" />}
            </button>

            <button
              onClick={() => setNotifOpen(true)}
              className="relative p-2 rounded-xl btn-secondary"
              title="Notification Center"
            >
              <Bell className="w-4 h-4" />
              {unreadCount > 0 && (
                <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-rose-500 text-white text-[10px] flex items-center justify-center font-bold">
                  {unreadCount}
                </span>
              )}
            </button>

            <button
              onClick={() => setQuickAddOpen(true)}
              className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-medium flex items-center gap-1.5"
            >
              <Plus className="w-4 h-4" />
              <span className="hidden sm:inline">Quick Add</span>
            </button>
          </div>
        </header>

        {/* Active View */}
        <main className="flex-1 p-3 sm:p-4 md:p-6 pb-24 md:pb-6 overflow-y-auto min-w-0">
          {activeView === "dashboard" && (
            <DashboardView
              user={user}
              tasks={tasks}
              reminders={reminders}
              studyPlans={studyPlans}
              onQuickAdd={() => setQuickAddOpen(true)}
              onNavigate={setActiveView}
              onRefresh={loadWorkspaceData}
            />
          )}
          {activeView === "my-day" && <MyDayView onNavigate={setActiveView} onRefresh={loadWorkspaceData} />}
          {activeView === "study" && (
            <StudyPlannerView plans={studyPlans} onRefresh={loadWorkspaceData} onRequestDelete={setDeleteTarget} />
          )}
          {activeView === "tasks" && (
            <TasksView
              tasks={tasks}
              lists={lists}
              categories={categories}
              onRefresh={loadWorkspaceData}
              onRequestDelete={setDeleteTarget}
            />
          )}
          {activeView === "reminders" && (
            <RemindersView reminders={reminders} onRefresh={loadWorkspaceData} onRequestDelete={setDeleteTarget} />
          )}
          {activeView === "calendar" && <CalendarView onRequestDelete={setDeleteTarget} />}
          {activeView === "habits" && <HabitsGoalsView onRequestDelete={setDeleteTarget} />}
          {activeView === "focus" && <FocusView tasks={tasks} studyPlans={studyPlans} onRefresh={loadWorkspaceData} />}
          {activeView === "notepad" && (
            <NotepadView onRefresh={loadWorkspaceData} onRequestDelete={setDeleteTarget} />
          )}
          {activeView === "notes" && <NotesView onRequestDelete={setDeleteTarget} />}
          {activeView === "history" && <WorkHistoryView onRefresh={loadWorkspaceData} />}
          {activeView === "reports" && <ReportsView />}
          {activeView === "assistant" && <AssistantView onRefresh={loadWorkspaceData} />}
          {activeView === "settings" && userSettings && (
            <SettingsView
              user={user}
              settings={userSettings}
              onUpdated={loadWorkspaceData}
              onOpenRecycleBin={() => setActiveView("history")}
            />
          )}
        </main>
      </div>

      <QuickAddModal open={quickAddOpen} onClose={() => setQuickAddOpen(false)} onCreated={loadWorkspaceData} />

      {/* Mobile Bottom Navigation Bar (Android / Small Screens) */}
      <nav
        aria-label="Mobile quick navigation"
        className="md:hidden fixed bottom-0 left-0 right-0 z-30 topbar-surface border-t border-theme border-b-0 backdrop-blur-md pb-safe"
      >
        <div className="grid grid-cols-5">
          {[
            { id: "dashboard", label: "Home", icon: Home },
            { id: "my-day", label: "My Day", icon: Sun },
            { id: "study", label: "Study", icon: BookOpen },
            { id: "tasks", label: "Tasks", icon: CheckSquare },
          ].map((it) => {
            const Icon = it.icon;
            const active = activeView === it.id;
            return (
              <button
                key={it.id}
                onClick={() => setActiveView(it.id)}
                className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium touch-target ${
                  active ? "text-indigo-500" : "text-muted"
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{it.label}</span>
              </button>
            );
          })}
          <button
            onClick={() => setMobileMenuOpen(true)}
            className={`flex flex-col items-center justify-center gap-0.5 py-2 text-[10px] font-medium touch-target ${
              !["dashboard", "my-day", "study", "tasks"].includes(activeView) ? "text-indigo-500" : "text-muted"
            }`}
          >
            <Menu className="w-4 h-4" />
            <span>More</span>
          </button>
        </div>
      </nav>
      <NotificationCenter
        open={notifOpen}
        onClose={() => setNotifOpen(false)}
        logs={notificationLogs}
        permissionStatus={permissionStatus}
        onRefresh={loadWorkspaceData}
        onNavigate={setActiveView}
      />
      <ConfirmDeleteModal
        target={deleteTarget}
        onCancel={() => setDeleteTarget(null)}
        onConfirm={executeConfirmedDelete}
      />
      <UndoToast items={undoItems} onUndo={handleUndoDelete} onDismiss={() => setUndoItems(null)} />
    </div>
  );
}
