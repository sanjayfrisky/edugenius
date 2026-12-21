"use client";

import { ReactNode } from "react";
import ChatSidebar from "@/components/ChatSidebar";
import TopNav, { TopNavSection } from "@/components/TopNav";
import { Conversation } from "@/types/study-pack";

interface ResponsiveLayoutProps {
  activeSection: TopNavSection;
  onSelectSection: (section: TopNavSection) => void;
  mobileDrawerOpen: boolean;
  onToggleMobileDrawer: () => void;
  onCloseMobileDrawer: () => void;
  sidebarCollapsed: boolean;
  onToggleSidebar: () => void;
  backendOnline: boolean | null;
  user: {
    fullName: string;
    email: string;
  };
  conversations: Conversation[];
  activeConversationId: string | null;
  onNewChat: () => void;
  onSelectConversation: (conversationId: string) => void;
  onRenameConversation: (conversationId: string, newTitle: string) => void;
  onDeleteConversation: (conversationId: string) => void;
  onLogout: () => void;
  isLoggingOut: boolean;
  isLoadingConversations?: boolean;
  children: ReactNode;
}

export default function ResponsiveLayout({
  activeSection,
  onSelectSection,
  mobileDrawerOpen,
  onToggleMobileDrawer,
  onCloseMobileDrawer,
  sidebarCollapsed,
  onToggleSidebar,
  backendOnline,
  user,
  conversations,
  activeConversationId,
  onNewChat,
  onSelectConversation,
  onRenameConversation,
  onDeleteConversation,
  onLogout,
  isLoggingOut,
  isLoadingConversations,
  children,
}: ResponsiveLayoutProps) {
  return (
    <div className="flex h-screen flex-col overflow-hidden bg-main">
      <TopNav
        activeSection={activeSection}
        onSelectSection={onSelectSection}
        onToggleMobileDrawer={onToggleMobileDrawer}
        sidebarCollapsed={sidebarCollapsed}
        onToggleSidebar={onToggleSidebar}
        backendOnline={backendOnline}
        user={user}
        onLogout={onLogout}
        isLoggingOut={isLoggingOut}
      />

      <div className="flex min-h-0 flex-1 pt-16">
        <ChatSidebar
          conversations={conversations}
          activeConversationId={activeConversationId}
          onNewChat={onNewChat}
          onSelectConversation={onSelectConversation}
          onRenameConversation={onRenameConversation}
          onDeleteConversation={onDeleteConversation}
          mobileOpen={mobileDrawerOpen}
          onCloseMobile={onCloseMobileDrawer}
          collapsed={sidebarCollapsed}
          user={user}
          onOpenSettings={() => onSelectSection("settings")}
          onLogout={onLogout}
          isLoggingOut={isLoggingOut}
          isLoadingConversations={isLoadingConversations}
        />

        <main className="flex min-h-0 min-w-0 flex-1 flex-col overflow-y-auto">
          {children}
        </main>
      </div>
    </div>
  );
}
