"use client";

import { useEffect, useRef, useState } from "react";
import {
  BookOpen,
  ChevronDown,
  LayoutDashboard,
  LogOut,
  Menu,
  MessageSquare,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  User,
} from "lucide-react";

export type TopNavSection = "chat" | "dashboard" | "settings";

interface TopNavProps {
  activeSection: TopNavSection;
  onSelectSection: (section: TopNavSection) => void;
  sidebarOpen: boolean;
  onToggleSidebar: () => void;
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
  { id: "settings", label: "Settings", icon: Settings },
];

export default function TopNav({
  activeSection,
  onSelectSection,
  sidebarOpen,
  onToggleSidebar,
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

  const initials = user.fullName
    .split(" ")
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? "")
    .join("") || "S";

  return (
    <header className="fixed inset-x-0 top-0 z-40 flex h-16 items-center justify-between border-b border-slate-200 bg-white/95 px-3 backdrop-blur sm:px-5">
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Mobile & Tablet Drawer Trigger */}
        <button
          type="button"
          onClick={onToggleMobileDrawer}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-slate-600 transition hover:bg-slate-100 hover:text-slate-900 lg:hidden"
          aria-label="Open chat sidebar"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Desktop Sidebar Collapse Toggle */}
        <button
          type="button"
          onClick={onToggleSidebar}
          className="hidden h-9 w-9 items-center justify-center rounded-lg text-slate-500 transition hover:bg-slate-100 hover:text-slate-900 lg:inline-flex"
          aria-label={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
          title={sidebarOpen ? "Collapse sidebar" : "Expand sidebar"}
        >
          {sidebarOpen ? (
            <PanelLeftClose className="h-5 w-5" />
          ) : (
            <PanelLeftOpen className="h-5 w-5" />
          )}
        </button>

        {/* EduGenius AI Logo & Name */}
        <button
          type="button"
          onClick={() => onSelectSection("chat")}
          className="flex items-center gap-2.5 text-left"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-600 to-purple-600 text-white shadow-sm">
            <BookOpen className="h-5 w-5" />
          </div>
          <div className="hidden sm:block">
            <span className="block text-sm font-bold tracking-tight text-slate-900">
              EduGenius AI
            </span>
            <span className="block text-[11px] font-medium text-slate-400">
              Study Assistant
            </span>
          </div>
        </button>
      </div>

      {/* Center Horizontal Navigation */}
      <nav
        aria-label="Primary navigation"
        className="flex items-center gap-1 rounded-xl bg-slate-100/80 p-1"
      >
        {TOP_NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const isActive = activeSection === item.id;
          return (
            <button
              key={item.id}
              type="button"
              onClick={() => onSelectSection(item.id)}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition sm:px-3.5 sm:text-sm ${
                isActive
                  ? "bg-white text-indigo-700 shadow-sm ring-1 ring-indigo-200/80"
                  : "text-slate-600 hover:bg-white/60 hover:text-slate-900"
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              <span>{item.label}</span>
            </button>
          );
        })}
      </nav>

      {/* Right Status & User Profile Avatar Menu */}
      <div className="relative flex items-center gap-2.5" ref={menuRef}>
        <span
          className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11px] font-medium text-slate-600 md:inline-flex"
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
                ? "bg-emerald-500"
                : backendOnline === false
                ? "bg-rose-500"
                : "bg-amber-400 animate-pulse"
            }`}
          />
          {backendOnline === true
            ? "AI Ready"
            : backendOnline === false
            ? "Offline"
            : "Checking"}
        </span>

        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          className="flex items-center gap-2 rounded-full border border-slate-200 bg-white p-1 pr-2.5 text-left transition hover:border-indigo-200 hover:bg-slate-50"
          aria-expanded={menuOpen}
          aria-haspopup="menu"
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-indigo-600 text-xs font-bold text-white">
            {initials}
          </div>
          <span className="hidden max-w-[110px] truncate text-xs font-semibold text-slate-700 sm:inline">
            {user.fullName}
          </span>
          <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
        </button>

        {menuOpen && (
          <div
            role="menu"
            className="absolute right-0 top-12 z-50 w-60 rounded-2xl border border-slate-200 bg-white p-2 shadow-lg"
          >
            <div className="border-b border-slate-100 px-3 py-2.5">
              <p className="truncate text-sm font-semibold text-slate-900">
                {user.fullName}
              </p>
              <p className="truncate text-xs text-slate-500">{user.email}</p>
            </div>

            <div className="py-1">
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  onSelectSection("settings");
                  setMenuOpen(false);
                }}
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-slate-700 transition hover:bg-slate-100"
              >
                <User className="h-4 w-4 text-slate-500" />
                Account & Settings
              </button>
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setMenuOpen(false);
                  onLogout();
                }}
                disabled={isLoggingOut}
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-rose-600 transition hover:bg-rose-50 disabled:opacity-60"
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
