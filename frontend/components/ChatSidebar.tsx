"use client";

import { useEffect, useRef, useState } from "react";
import {
  Check,
  Loader2,
  LogOut,
  MessageSquare,
  MoreHorizontal,
  Pencil,
  Plus,
  Search,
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
  user: {
    fullName: string;
    email: string;
  };
  onOpenSettings: () => void;
  onLogout: () => void;
  isLoggingOut: boolean;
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
  user,
  onOpenSettings,
  onLogout,
  isLoggingOut,
}: ChatSidebarProps) {
  const [searchQuery, setSearchQuery] = useState("");
  const [menuOpenId, setMenuOpenId] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingTitle, setEditingTitle] = useState("");
  const menuRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (menuRef.current && !menuRef.current.contains(event.target as Node)) {
        setMenuOpenId(null);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const filteredConversations = conversations.filter((conv) =>
    conv.title.toLowerCase().includes(searchQuery.trim().toLowerCase())
  );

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
      {/* Top: New Chat + Search */}
      <div className="space-y-3 border-b border-line p-3.5">
        <div className="flex items-center justify-between gap-2">
          <button
            type="button"
            onClick={() => {
              onNewChat();
              onCloseMobile();
            }}
            className="flex flex-1 items-center justify-center gap-2 rounded-xl bg-accent px-3.5 py-2.5 text-sm font-semibold text-white shadow-xs transition hover:bg-accent-hover"
          >
            <Plus className="h-4 w-4" />
            <span>New Chat</span>
          </button>

          <button
            type="button"
            onClick={onCloseMobile}
            className="rounded-lg p-2 text-muted hover:bg-secondary hover:text-ink lg:hidden"
            aria-label="Close sidebar"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search conversations..."
            className="w-full rounded-xl border border-line bg-main py-2 pl-8 pr-3 text-xs text-ink placeholder:text-muted focus:border-accent focus:outline-none"
          />
        </div>
      </div>

      {/* Middle: Recent Chats */}
      <div className="flex-1 overflow-y-auto px-2.5 py-3" ref={menuRef}>
        <div className="mb-2 px-2 text-[11px] font-semibold uppercase tracking-wider text-muted">
          Recent Chats
        </div>

        {filteredConversations.length === 0 ? (
          <div className="rounded-xl border border-dashed border-line-strong bg-main/60 px-3 py-6 text-center text-xs text-muted">
            {searchQuery.trim()
              ? "No matching conversations."
              : "No conversations yet. Start a new chat!"}
          </div>
        ) : (
          <ul className="space-y-1">
            {filteredConversations.map((conv) => {
              const isActive = conv.id === activeConversationId;
              const isEditing = editingId === conv.id;

              return (
                <li key={conv.id} className="relative">
                  {isEditing ? (
                    <div className="flex items-center gap-1 rounded-xl border border-line bg-secondary px-2 py-1.5">
                      <input
                        type="text"
                        value={editingTitle}
                        onChange={(e) => setEditingTitle(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") commitRename(conv.id);
                          if (e.key === "Escape") setEditingId(null);
                        }}
                        autoFocus
                        className="min-w-0 flex-1 rounded bg-card px-2 py-1 text-xs text-ink focus:outline-none focus:ring-1 focus:ring-accent"
                      />
                      <button
                        type="button"
                        onClick={() => commitRename(conv.id)}
                        className="rounded p-1 text-success-ink hover:bg-success-soft"
                        aria-label="Save title"
                      >
                        <Check className="h-3.5 w-3.5" />
                      </button>
                      <button
                        type="button"
                        onClick={() => setEditingId(null)}
                        className="rounded p-1 text-muted hover:bg-card"
                        aria-label="Cancel rename"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : (
                    <div
                      className={`group flex items-center justify-between rounded-xl px-2.5 py-2 text-sm transition ${
                        isActive
                          ? "bg-success-soft text-success-ink ring-1 ring-line-strong"
                          : "text-ink hover:bg-secondary"
                      }`}
                    >
                      <button
                        type="button"
                        onClick={() => {
                          onSelectConversation(conv.id);
                          onCloseMobile();
                        }}
                        className="flex min-w-0 flex-1 items-center gap-2.5 text-left"
                      >
                        <MessageSquare
                          className={`h-4 w-4 shrink-0 ${
                            isActive ? "text-success-ink" : "text-muted"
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
                        className={`ml-1 rounded-lg p-1 text-muted transition hover:bg-card hover:text-ink ${
                          menuOpenId === conv.id
                            ? "opacity-100"
                            : "opacity-0 group-hover:opacity-100 focus:opacity-100"
                        }`}
                        aria-label="Conversation options"
                      >
                        <MoreHorizontal className="h-4 w-4" />
                      </button>
                    </div>
                  )}

                  {menuOpenId === conv.id && (
                    <div className="absolute right-2 top-9 z-50 w-36 rounded-xl border border-line bg-card p-1 shadow-xl">
                      <button
                        type="button"
                        onClick={() => startRename(conv)}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-ink hover:bg-secondary"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        Rename
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setMenuOpenId(null);
                          onDeleteConversation(conv.id);
                        }}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs text-error-ink hover:bg-error-soft"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Delete
                      </button>
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Bottom: User Profile, Account & Logout */}
      <div className="space-y-2 border-t border-line p-3">
        <button
          type="button"
          onClick={() => {
            onOpenSettings();
            onCloseMobile();
          }}
          className="flex w-full items-center gap-2.5 rounded-xl border border-line bg-main p-2.5 text-left transition hover:bg-secondary"
        >
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-xs font-bold text-white">
            {initials}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-ink">
              {user.fullName}
            </p>
            <p className="truncate text-[11px] text-muted">{user.email}</p>
          </div>
        </button>

        <button
          type="button"
          onClick={onLogout}
          disabled={isLoggingOut}
          className="flex w-full items-center justify-center gap-2 rounded-xl border border-line bg-card px-3 py-2 text-xs font-medium text-muted transition hover:bg-secondary hover:text-ink disabled:opacity-60"
        >
          {isLoggingOut ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <LogOut className="h-3.5 w-3.5" />
          )}
          {isLoggingOut ? "Signing out..." : "Sign out"}
        </button>
      </div>
    </div>
  );

  return (
    <ResizableSidebar mobileOpen={mobileOpen} onCloseMobile={onCloseMobile}>
      {sidebarBody}
    </ResizableSidebar>
  );
}
