"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  BookOpen,
  Check,
  ChevronUp,
  Loader2,
  LogOut,
  MessageSquare,
  MoreHorizontal,
  Pencil,
  Plus,
  Search,
  Settings,
  Trash2,
  X,
} from "lucide-react";
import ResizableSidebar from "@/components/ResizableSidebar";
import { Conversation } from "@/types/study-pack";

interface ChatSidebarProps {
  conversations: Conversation[];
  activeConversationId: string | null;
  onNewChat: () => void;
  onSelectConversation: (conversationId: string) => void;
  onRenameConversation: (conversationId: string, newTitle: string) => void;
  onDeleteConversation: (conversationId: string) => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  collapsed?: boolean;
  user: {
    fullName: string;
    email: string;
  };
  onOpenSettings: () => void;
  onLogout: () => void;
  isLoggingOut: boolean;
  isLoadingConversations?: boolean;
}

type ConversationGroupLabel = "Today" | "Yesterday" | "Previous 7 days" | "Older";

function getConversationGroup(conv: Conversation): ConversationGroupLabel {
  const rawDate = conv.updatedAt || conv.createdAt;
  const date = new Date(rawDate);
  if (Number.isNaN(date.getTime())) return "Older";

  const now = new Date();
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const startOfYesterday = new Date(startOfToday);
  startOfYesterday.setDate(startOfToday.getDate() - 1);
  const startOfLast7Days = new Date(startOfToday);
  startOfLast7Days.setDate(startOfToday.getDate() - 7);

  if (date >= startOfToday) return "Today";
  if (date >= startOfYesterday) return "Yesterday";
  if (date >= startOfLast7Days) return "Previous 7 days";
  return "Older";
}

export default function ChatSidebar({
  conversations,
  activeConversationId,
  onNewChat,
  onSelectConversation,
  onRenameConversation,
  onDeleteConversation,
  mobileOpen,
  onCloseMobile,
  collapsed = false,
  user,
  onOpenSettings,
  onLogout,
  isLoggingOut,
  isLoadingConversations = false,
}: ChatSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<Conversation | null>(null);
  const menuRef = useRef<HTMLDivElement>(null);
  const profileRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpenId(null);
      }
      if (profileRef.current && !profileRef.current.contains(event.target as Node)) {
        setProfileMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const filteredConversations = useMemo(
    () =>
      conversations.filter((conv) =>
        conv.title.toLowerCase().includes(searchQuery.trim().toLowerCase())
      ),
    [conversations, searchQuery]
  );

  const groupedConversations = useMemo(() => {
    const order: ConversationGroupLabel[] = [
      "Today",
      "Yesterday",
      "Previous 7 days",
      "Older",
    ];
    const buckets: Record<ConversationGroupLabel, Conversation[]> = {
      Today: [],
      Yesterday: [],
      "Previous 7 days": [],
      Older: [],
    };
    for (const conv of filteredConversations) {
      buckets[getConversationGroup(conv)].push(conv);
    }
    return order
      .map((label) => ({ label, items: buckets[label] }))
      .filter((group) => group.items.length > 0);
  }, [filteredConversations]);

  const startRename = (conv: Conversation) => {
    setEditingId(conv.id);
    setEditingTitle(conv.title);
    setMenuOpenId(null);
  };

  const commitRename = (conversationId: string) => {
    const trimmed = editingTitle.trim();
    if (trimmed) {
      onRenameConversation(conversationId, trimmed);
    }
    setEditingId(null);
    setEditingTitle("");
  };

  const initials =
    user.fullName
      .split(" ")
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "S";

  const sidebarBody = (
    <div className="flex h-full w-full flex-col justify-between bg-card text-ink">
      {/* Top: Brand (mobile), New Chat + Search */}
      <div className="space-y-3 border-b border-line p-4">
        <div className="flex items-center justify-between gap-2 lg:hidden">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-on-primary">
              <BookOpen className="h-4 w-4" />
            </div>
            <span className="text-sm font-semibold tracking-tight text-ink">
              EduGenius AI
            </span>
          </div>
          <button
            type="button"
            onClick={onCloseMobile}
            className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-muted transition duration-150 hover:bg-secondary hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <button
          type="button"
          onClick={() => {
            onNewChat();
            onCloseMobile();
          }}
          className="flex h-10 w-full items-center justify-center gap-2 rounded-xl bg-accent px-4 text-sm font-semibold text-on-primary shadow-xs transition duration-150 hover:bg-accent-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-card"
        >
          <Plus className="h-4 w-4" />
          <span>New Chat</span>
        </button>

        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search conversations..."
            aria-label="Search conversations"
            className="h-9 w-full rounded-lg border border-line bg-main pl-8 pr-3 text-xs text-ink placeholder:text-muted transition duration-150 focus:border-accent focus:outline-none focus:ring-2 focus:ring-accent/20"
          />
        </div>
      </div>

      {/* Middle: Grouped Recent Chats */}
      <div className="flex-1 overflow-y-auto px-3 py-3" ref={menuRef}>
        {groupedConversations.length === 0 ? (
          <div className="rounded-xl border border-dashed border-line bg-main/60 px-3 py-6 text-center text-xs text-muted">
            {isLoadingConversations
              ? "Loading your conversations…"
              : searchQuery.trim()
              ? "No matching conversations."
              : "No conversations yet. Start a new chat!"}
          </div>
        ) : (
          <div className="space-y-4">
            {groupedConversations.map((group) => (
              <section key={group.label} aria-label={group.label}>
                <div className="mb-1.5 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted">
                  {group.label}
                </div>
                <ul className="space-y-1">
                  {group.items.map((conv) => {
                    const isActive = conv.id === activeConversationId;
                    const isEditing = editingId === conv.id;

                    return (
                      <li key={conv.id} className="relative">
                        {isEditing ? (
                          <div className="flex items-center gap-1 rounded-lg border border-line bg-secondary px-2 py-1.5">
                            <input
                              type="text"
                              value={editingTitle}
                              onChange={(e) => setEditingTitle(e.target.value)}
                              onKeyDown={(e) => {
                                if (e.key === "Enter") commitRename(conv.id);
                                if (e.key === "Escape") setEditingId(null);
                              }}
                              autoFocus
                              aria-label="Conversation title"
                              className="min-w-0 flex-1 rounded bg-card px-2 py-1 text-xs text-ink focus:outline-none focus:ring-2 focus:ring-accent"
                            />
                            <button
                              type="button"
                              onClick={() => commitRename(conv.id)}
                              className="rounded p-1 text-accent-ink hover:bg-accent-tint focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                              aria-label="Save title"
                            >
                              <Check className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => setEditingId(null)}
                              className="rounded p-1 text-muted hover:bg-card focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                              aria-label="Cancel rename"
                            >
                              <X className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        ) : (
                          <div
                            className={`group flex items-center justify-between rounded-lg px-2.5 py-2 text-sm transition duration-150 ${
                              isActive
                                ? "border-l-[3px] border-accent bg-accent-tint pl-[7px] text-ink"
                                : "border-l-[3px] border-transparent text-ink hover:bg-secondary"
                            }`}
                          >
                            <button
                              type="button"
                              onClick={() => {
                                onSelectConversation(conv.id);
                                onCloseMobile();
                              }}
                              className="flex min-w-0 flex-1 items-center gap-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent rounded"
                            >
                              <MessageSquare
                                className={`h-4 w-4 shrink-0 ${
                                  isActive ? "text-accent-ink" : "text-muted"
                                }`}
                              />
                              <span className="truncate text-xs font-medium">
                                {conv.title}
                              </span>
                            </button>

                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                setMenuOpenId((prev) =>
                                  prev === conv.id ? null : conv.id
                                );
                              }}
                              className={`ml-1 rounded-lg p-1 text-muted transition duration-150 hover:bg-card hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                                menuOpenId === conv.id
                                  ? "opacity-100"
                                  : "opacity-100 sm:opacity-0 sm:group-hover:opacity-100 sm:focus:opacity-100"
                              }`}
                              aria-label="Conversation options"
                              aria-expanded={menuOpenId === conv.id}
                            >
                              <MoreHorizontal className="h-4 w-4" />
                            </button>
                          </div>
                        )}

                        {menuOpenId === conv.id && (
                          <div className="absolute right-2 top-9 z-50 w-36 rounded-xl border border-line bg-card p-1 shadow-lg">
                            <button
                              type="button"
                              onClick={() => startRename(conv)}
                              className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-ink transition duration-150 hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                            >
                              <Pencil className="h-3.5 w-3.5" />
                              Rename
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setMenuOpenId(null);
                                setDeleteTarget(conv);
                              }}
                              className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-error-ink transition duration-150 hover:bg-error-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                              Delete Conversation
                            </button>
                          </div>
                        )}
                      </li>
                    );
                  })}
                </ul>
              </section>
            ))}
          </div>
        )}
      </div>

      {deleteTarget && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/50 p-4" onMouseDown={(event) => { if (event.target === event.currentTarget) setDeleteTarget(null); }}>
          <section role="dialog" aria-modal="true" aria-labelledby="delete-conversation-title" className="w-full max-w-sm rounded-2xl border border-line bg-card p-5 shadow-xl">
            <h2 id="delete-conversation-title" className="text-base font-semibold text-ink">Delete conversation?</h2>
            <p className="mt-2 text-sm text-muted">“{deleteTarget.title}” and its messages will be permanently deleted.</p>
            <div className="mt-5 flex justify-end gap-2">
              <button type="button" onClick={() => setDeleteTarget(null)} className="rounded-lg border border-line px-3 py-2 text-sm text-ink hover:bg-secondary">Cancel</button>
              <button type="button" onClick={() => { onDeleteConversation(deleteTarget.id); setDeleteTarget(null); }} className="rounded-lg bg-error-ink px-3 py-2 text-sm font-medium text-white hover:opacity-90">Delete Conversation</button>
            </div>
          </section>
        </div>
      )}

      {/* Bottom: Compact User Profile Footer with Dropdown */}
      <div className="relative border-t border-line p-3" ref={profileRef}>
        {profileMenuOpen && (
          <div
            role="menu"
            className="absolute bottom-[calc(100%-4px)] left-3 right-3 z-50 rounded-xl border border-line bg-card p-1.5 shadow-lg"
          >
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setProfileMenuOpen(false);
                onOpenSettings();
                onCloseMobile();
              }}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-ink transition duration-150 hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <Settings className="h-3.5 w-3.5 text-muted" />
              Settings
            </button>
            <button
              type="button"
              role="menuitem"
              onClick={() => {
                setProfileMenuOpen(false);
                onLogout();
              }}
              disabled={isLoggingOut}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-xs font-medium text-error-ink transition duration-150 hover:bg-error-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-60"
            >
              {isLoggingOut ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <LogOut className="h-3.5 w-3.5" />
              )}
              {isLoggingOut ? "Signing out..." : "Sign out"}
            </button>
          </div>
        )}

        <button
          type="button"
          onClick={() => setProfileMenuOpen((prev) => !prev)}
          aria-expanded={profileMenuOpen}
          aria-haspopup="menu"
          className="flex w-full items-center gap-2.5 rounded-xl border border-line bg-main p-2 text-left transition duration-150 hover:bg-secondary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-bold text-on-primary">
            {initials}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-ink">
              {user.fullName}
            </p>
            <p className="truncate text-[11px] text-muted">{user.email}</p>
          </div>
          <ChevronUp
            className={`h-4 w-4 shrink-0 text-muted transition-transform duration-150 ${
              profileMenuOpen ? "rotate-180" : ""
            }`}
          />
        </button>
      </div>
    </div>
  );

  return (
    <ResizableSidebar
      mobileOpen={mobileOpen}
      onCloseMobile={onCloseMobile}
      collapsed={collapsed}
    >
      {sidebarBody}
    </ResizableSidebar>
  );
}
