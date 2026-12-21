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
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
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
  sidebarCollapsed,
  onToggleSidebar,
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
    <header className="fixed inset-x-0 top-0 z-40 flex h-16 items-center justify-between border-b border-line bg-accent px-3 text-on-primary transition-colors duration-150 sm:px-5">
      <div className="flex items-center gap-2 sm:gap-3">
        {/* Mobile & Tablet Drawer Trigger */}
        <button
          type="button"
          onClick={onToggleMobileDrawer}
          className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-on-primary/85 transition duration-150 hover:bg-on-primary/15 hover:text-on-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-on-primary lg:hidden"
          aria-label="Open navigation drawer"
        >
          <Menu className="h-5 w-5" />
        </button>

        {/* Desktop Sidebar Collapse Toggle */}
        <button
          type="button"
          onClick={onToggleSidebar}
          className="hidden h-9 w-9 items-center justify-center rounded-lg text-on-primary/85 transition duration-150 hover:bg-on-primary/15 hover:text-on-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-on-primary lg:inline-flex"
          aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {sidebarCollapsed ? (
            <PanelLeftOpen className="h-5 w-5" />
          ) : (
            <PanelLeftClose className="h-5 w-5" />
          )}
        </button>

        {/* EduGenius AI Logo & Name */}
        <button
          type="button"
          onClick={() => onSelectSection("chat")}
          className="flex items-center gap-2.5 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-on-primary"
        >
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-on-primary/15 text-on-primary">
            <BookOpen className="h-5 w-5" />
          </div>
          <div className="hidden sm:block">
            <span className="block text-xs font-bold uppercase tracking-[0.16em] text-on-primary">
              EDUGENIUS.AI
            </span>
            <span className="block text-[10px] font-medium uppercase tracking-[0.2em] text-on-primary/75">
              STUDY ASSISTANT
            </span>
          </div>
        </button>
      </div>

      {/* Center Horizontal Navigation */}
      <nav
        aria-label="Primary navigation"
        className="flex items-center gap-1 rounded-xl bg-on-primary/10 p-1"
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
              className={`inline-flex h-8 items-center gap-1.5 rounded-lg px-2.5 text-xs font-semibold transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-on-primary sm:px-3.5 sm:text-sm ${
                isActive
                  ? "bg-main text-accent-ink shadow-xs"
                  : "text-on-primary/85 hover:bg-on-primary/15 hover:text-on-primary"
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
          className="hidden items-center gap-1.5 rounded-full bg-on-primary/15 px-2.5 py-1 text-[11px] font-medium text-on-primary md:inline-flex"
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
                ? "bg-highlight"
                : backendOnline === false
                ? "bg-error-ink"
                : "bg-on-primary/60 animate-pulse"
            }`}
          />
          {backendOnline === true
            ? "AI Ready"
            : backendOnline === false
            ? "Offline"
            : "Checking"}
        </span>

        <ThemeToggle variant="icon" onPrimary />

        <button
          type="button"
          onClick={() => setMenuOpen((prev) => !prev)}
          className="flex h-9 items-center gap-2 rounded-full bg-on-primary/15 p-1 pr-2.5 text-left text-on-primary transition duration-150 hover:bg-on-primary/25 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-on-primary"
          aria-expanded={menuOpen}
          aria-haspopup="menu"
          aria-label="User profile menu"
        >
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-main text-xs font-bold text-accent-ink">
            {initials}
          </div>
          <span className="hidden max-w-[110px] truncate text-xs font-semibold text-on-primary sm:inline">
            {user.fullName}
          </span>
          <ChevronDown className="h-3.5 w-3.5 text-on-primary/80" />
        </button>

        {menuOpen && (
          <div
            role="menu"
            className="absolute right-0 top-12 z-50 w-60 rounded-2xl border border-line bg-card p-2 text-ink shadow-lg"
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
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-ink transition duration-150 hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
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
                className="flex w-full items-center gap-2.5 rounded-xl px-3 py-2 text-sm text-error-ink transition duration-150 hover:bg-error-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-60"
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
