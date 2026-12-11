"use client";

import {
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  LayoutDashboard,
  Loader2,
  LogOut,
  Menu,
  Settings,
  Sparkles,
  WifiOff,
  X,
} from "lucide-react";

export type NavTab =
  | "dashboard"
  | "generate"
  | "materials"
  | "quiz"
  | "settings";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  hasStudyPack: boolean;
  backendOnline: boolean | null;
  mobileOpen: boolean;
  onToggleMobile: (open: boolean) => void;
  user?: {
    fullName: string;
    email: string;
  };
  onLogout?: () => void;
  isLoggingOut?: boolean;
}

const NAV_ITEMS: {
  id: NavTab;
  label: string;
  icon: typeof LayoutDashboard;
}[] = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "generate", label: "Generate Study Guide", icon: Sparkles },
  { id: "materials", label: "My Study Materials", icon: BookOpen },
  { id: "quiz", label: "Quiz", icon: ClipboardCheck },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function Sidebar({
  activeTab,
  onSelectTab,
  hasStudyPack,
  backendOnline,
  mobileOpen,
  onToggleMobile,
  user,
  onLogout,
  isLoggingOut = false,
}: SidebarProps) {
  const handleNavClick = (tab: NavTab) => {
    onSelectTab(tab);
    onToggleMobile(false);
  };

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-slate-900 text-slate-100">
      <div>
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-5">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-600 text-white shadow-sm">
              <BookOpen className="h-5 w-5" />
            </div>
            <div>
              <span className="block text-base font-semibold tracking-tight text-white">
                EduGenius AI
              </span>
              <span className="block text-xs text-slate-400">
                Study Guide Studio
              </span>
            </div>
          </div>
          <button
            type="button"
            onClick={() => onToggleMobile(false)}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <nav className="space-y-1.5 px-3 py-5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const isActive = activeTab === item.id;
            const showBadge =
              (item.id === "materials" || item.id === "quiz") && hasStudyPack;

            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNavClick(item.id)}
                className={`flex w-full items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium transition-colors ${
                  isActive
                    ? "bg-indigo-600 text-white shadow-sm"
                    : "text-slate-300 hover:bg-slate-800/80 hover:text-white"
                }`}
              >
                <span className="flex items-center gap-3">
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{item.label}</span>
                </span>
                {showBadge && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      isActive
                        ? "bg-white/20 text-white"
                        : "bg-indigo-500/20 text-indigo-300"
                    }`}
                  >
                    Ready
                  </span>
                )}
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3 border-t border-slate-800 p-4">
        <div className="rounded-xl bg-slate-800/70 p-3">
          <div className="flex items-center gap-2 text-xs font-medium">
            {backendOnline === true ? (
              <>
                <CheckCircle2 className="h-4 w-4 text-emerald-400" />
                <span className="text-emerald-300">FastAPI Backend Online</span>
              </>
            ) : backendOnline === false ? (
              <>
                <WifiOff className="h-4 w-4 text-rose-400" />
                <span className="text-rose-300">Backend Offline</span>
              </>
            ) : (
              <span className="text-slate-400">Checking backend...</span>
            )}
          </div>
          <p className="mt-1 text-[11px] text-slate-400">
            Gemini, Groq &amp; Mistral fallback
          </p>
        </div>

        {user && (
          <div className="rounded-xl bg-slate-800/50 p-3">
            <p className="truncate text-xs font-semibold text-white">
              {user.fullName}
            </p>
            <p className="truncate text-[11px] text-slate-400">{user.email}</p>
            {onLogout && (
              <button
                type="button"
                onClick={onLogout}
                disabled={isLoggingOut}
                className="mt-2.5 inline-flex w-full items-center justify-center gap-2 rounded-lg border border-slate-700 bg-slate-800 px-3 py-1.5 text-xs font-medium text-slate-200 transition-colors hover:bg-slate-700 hover:text-white disabled:opacity-60"
              >
                {isLoggingOut ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    Signing out...
                  </>
                ) : (
                  <>
                    <LogOut className="h-3.5 w-3.5" />
                    Sign out
                  </>
                )}
              </button>
            )}
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Mobile top bar */}
      <div className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-200 bg-white px-4 py-3 lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-600 text-white">
            <BookOpen className="h-4 w-4" />
          </div>
          <span className="text-sm font-semibold text-slate-900">
            EduGenius AI
          </span>
        </div>
        <button
          type="button"
          onClick={() => onToggleMobile(true)}
          className="rounded-lg border border-slate-200 p-2 text-slate-600 hover:bg-slate-50"
          aria-label="Open navigation"
        >
          <Menu className="h-5 w-5" />
        </button>
      </div>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-slate-950/50"
            onClick={() => onToggleMobile(false)}
          />
          <aside className="relative z-50 w-72 max-w-[85vw]">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Desktop sidebar */}
      <aside className="hidden w-68 shrink-0 lg:block">{sidebarContent}</aside>
    </>
  );
}
