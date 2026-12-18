"use client";

import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  ChevronDown,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  Plug,
  Settings,
  User,
} from "lucide-react";
import ThemeToggle from "@/components/ThemeToggle";

export type TopNavSection = "chat" | "dashboard" | "plugins" | "settings";

interface TopNavProps {
  activeSection: TopNavSection;
  onSelectSection: (section: TopNavSection) => void;
  onToggleMobileDrawer: () => void;
  backendOnline: boolean | null;
  user: {
    fullName: string;
    email: string;
  };
  onLogout: () => void;
  isLoggingOut: boolean;
}

const TOP_NAV_ITEMS: {
  id: TopNavSection;
  label: string;
  icon: typeof MessageSquare;
}[] = [
  { id: "chat", label: "Chat", icon: MessageSquare },
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "plugins", label: "Plugins", icon: Plug },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function TopNav({
  activeSection,
  onSelectSection,
  onToggleMobileDrawer,
  backendOnline,
  user,
  onLogout,
  isLoggingOut,
}: TopNavProps) {
  const [menuOpen, setMenuOpen] = useState(false);
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const initials =
    user.fullName
      .split(" ")
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "S";

  return (
    <header className="fixed inset-x-0 top-0 z-40 flex h-16 items-center justify-between border-b border-line bg-card/95 px-3 backdrop-blur-md transition-colors sm:px-5">
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Mobile & Tablet Drawer Trigger */}
        <button
          type="button"
          onClick={onToggleMobileDrawer}
          className="inline-flex h-9 w-9 items-center justify-center rounded-xl text-muted transition hover:bg-secondary hover:text-ink lg:hidden"
          aria-label="Open navigation drawer"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* EduGenius AI Logo & Name */}
        <button
          type="button"
          onClick={() => onSelectSection("chat")}
          className="flex items-center gap-2.5 text-left"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent text-white shadow-xs">
            <BookOpen className="h-5 w-5" />
          </div>
          <div className="hidden sm:block">
            <span className="block text-sm font-bold tracking-tight text-ink">
              EduGenius AI
            </span>
            <span className="block text-[11px] font-medium text-muted">
              Study Assistant
            </span>
          </div>
        </button>
      </div>

      {/* Center Horizontal Navigation */}
      <nav
        aria-label="Primary navigation"
        className="flex items-center gap-1 rounded-xl bg-secondary p-1"
      >
        {TOP_NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectSection(item.id)}
              aria-label={item.label}
              title={item.label}
              className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-xs font-semibold transition sm:px-3.5 sm:text-sm ${
                isActive
                  ? "bg-card text-accent-ink shadow-xs ring-1 ring-line"
                  : "text-muted hover:bg-card/60 hover:text-ink"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span className="hidden sm:inline">{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Right Status, Theme Toggle & User Profile Avatar Menu */}
      <div className="relative flex items-center gap-2" ref={menuRef}>
        <span
          className="hidden items-center gap-1.5 rounded-full border border-line bg-secondary px-2.5 py-1 text-[11px] font-medium text-ink md:inline-flex"
          title={
            backendOnline
              ? "FastAPI Backend Online"
              : backendOnline === false
              ? "Backend Offline"
              : "Checking backend"
          }
        >
          <span
            className={`h-2 w-2 rounded-full ${
              backendOnline === true
                ? "bg-emerald-600 dark:bg-emerald-400"
                : backendOnline === false
                ? "bg-rose-600 dark:bg-rose-400"
                : "bg-amber-500 animate-pulse"
            }`}
          />
          {backendOnline === true
            ? "AI Ready"
            : backendOnline === false
            ? "Offline"
            : "Checking"}
        </span>

        <ThemeToggle variant="icon" />

        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          className="flex items-center gap-2 rounded-full border border-line bg-card p-1 pr-2.5 text-left transition hover:border-line-strong hover:bg-secondary"
          aria-expanded={menuOpen}
          aria-haspopup="menu"
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-accent text-xs font-bold text-white">
            {initials}
          </div>
          <span className="hidden max-w-[110px] truncate text-xs font-semibold text-ink sm:inline">
            {user.fullName}
          </span>
          <ChevronDown className="h-3.5 w-3.5 text-muted" />
        </button>

        {menuOpen && (
          <div
            role="menu"
            className="absolute right-0 top-12 z-50 w-60 rounded-2xl border border-line bg-card p-2 shadow-lg"
          >
            <div className="border-b border-line px-3 py-2.5">
              <p className="truncate text-sm font-semibold text-ink">
                {user.fullName}
              </p>
              <p className="truncate text-xs text-muted">{user.email}</p>
            </div>

            <div className="py-1">
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  onSelectSection("settings");
                  setMenuOpen(false);
                }}
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-ink transition hover:bg-secondary"
              >
                <User className="h-4 w-4 text-muted" />
                Account &amp; Settings
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onLogout();
                }}
                disabled={isLoggingOut}
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-error-ink transition hover:bg-error-soft disabled:opacity-60"
              >
                <LogOut className="h-4 w-4" />
                {isLoggingOut ? "Signing out..." : "Sign out"}
              </button>
            </div>
          </div>
        )}
      </div>
    </header>
  );
}
