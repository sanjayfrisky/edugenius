"use client";

import { useMemo } from "react";
import { Conversation } from "@/types/study-pack";

export type ConversationGroupLabel = "Today" | "Yesterday" | "Previous 7 days" | "Older";
export interface ConversationGroup {
  label: ConversationGroupLabel;
  items: Conversation[];
}

function getConversationGroup(conversation: Conversation): ConversationGroupLabel {
  const date = new Date(conversation.updatedAt || conversation.createdAt);
  if (Number.isNaN(date.getTime())) return "Older";
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const yesterday = new Date(today);
  yesterday.setDate(today.getDate() - 1);
  const lastWeek = new Date(today);
  lastWeek.setDate(today.getDate() - 7);
  if (date >= today) return "Today";
  if (date >= yesterday) return "Yesterday";
  if (date >= lastWeek) return "Previous 7 days";
  return "Older";
}

export default function useConversationGroups(
  conversations: Conversation[],
  searchQuery: string,
): ConversationGroup[] {
  return useMemo(() => {
    const filtered = conversations.filter((conversation) =>
      conversation.title.toLowerCase().includes(searchQuery.trim().toLowerCase())
    );
    const order: ConversationGroupLabel[] = ["Today", "Yesterday", "Previous 7 days", "Older"];
    const buckets: Record<ConversationGroupLabel, Conversation[]> = {
      Today: [], Yesterday: [], "Previous 7 days": [], Older: [],
    };
    for (const conversation of filtered) buckets[getConversationGroup(conversation)].push(conversation);
    return order.map((label) => ({ label, items: buckets[label] })).filter((group) => group.items.length > 0);
  }, [conversations, searchQuery]);
}
