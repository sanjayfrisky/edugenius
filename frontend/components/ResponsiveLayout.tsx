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
  children: ReactNode;
}

export default function ResponsiveLayout({
  activeSection,
  onSelectSection,
  mobileDrawerOpen,
  onToggleMobileDrawer,
  onCloseMobileDrawer,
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
  children,
}: ResponsiveLayoutProps) {
  return (
    <div className="min-h-screen overflow-x-hidden bg-main">
      <TopNav
        activeSection={activeSection}
        onSelectSection={onSelectSection}
        onToggleMobileDrawer={onToggleMobileDrawer}
        backendOnline={backendOnline}
        user={user}
        onLogout={onLogout}
        isLoggingOut={isLoggingOut}
      />

      <div className="flex pt-16">
        <ChatSidebar
          conversations={conversations}
          activeConversationId={activeConversationId}
          onNewChat={onNewChat}
          onSelectConversation={onSelectConversation}
          onRenameConversation={onRenameConversation}
          onDeleteConversation={onDeleteConversation}
          mobileOpen={mobileDrawerOpen}
          onCloseMobile={onCloseMobileDrawer}
          user={user}
          onOpenSettings={() => onSelectSection("settings")}
          onLogout={onLogout}
          isLoggingOut={isLoggingOut}
        />

        <main className="min-w-0 flex-1">{children}</main>
      </div>
    </div>
  );
}
