import { createClient } from "@/lib/supabase/client";
import { ChatMessage, Conversation } from "@/types/study-pack";

const localStorageKey = (userId: string) =>
  `edugenius_conversations_v1_${userId}`;

function readLocalConversations(userId: string): Conversation[] {
  try {
    const raw = localStorage.getItem(localStorageKey(userId));
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

export function writeLocalConversations(
  userId: string,
  conversations: Conversation[]
): void {
  try {
    localStorage.setItem(
      localStorageKey(userId),
      JSON.stringify(conversations)
    );
  } catch {
    // Ignore storage quota errors
  }
}

export function generateUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}

export async function loadUserConversations(
  userId: string
): Promise<{ conversations: Conversation[]; source: "supabase" | "local" }> {
  const local = readLocalConversations(userId);
  try {
    const supabase = createClient();
    const { data: convRows, error: convError } = await supabase
      .from("conversations")
      .select("id, user_id, title, context_text, attachment_name, created_at, updated_at")
      .eq("user_id", userId)
      .order("updated_at", { ascending: false });

    if (convError) {
      return { conversations: local, source: "local" };
    }

    if (convRows.length === 0) {
      writeLocalConversations(userId, []);
      return { conversations: local, source: "supabase" };
    }

    const convIds = convRows.map((c) => c.id);
    const { data: msgRows, error: msgError } = await supabase
      .from("messages")
      .select("id, conversation_id, role, content, provider, attachment_name, created_at")
      .in("conversation_id", convIds)
      .order("created_at", { ascending: true });
    if (msgError) return { conversations: local, source: "local" };

    const messagesByConv = new Map<string, ChatMessage[]>();
    for (const row of msgRows ?? []) {
      const list = messagesByConv.get(row.conversation_id) ?? [];
      list.push({
        id: row.id,
        conversationId: row.conversation_id,
        role: row.role === "assistant" ? "assistant" : "user",
        content: row.content,
        provider: row.provider ?? undefined,
        attachmentName: row.attachment_name ?? undefined,
        createdAt: row.created_at,
      });
      messagesByConv.set(row.conversation_id, list);
    }

    const mapped: Conversation[] = convRows.map((c) => ({
      id: c.id,
      userId: c.user_id,
      title: c.title,
      contextText: c.context_text ?? undefined,
      attachmentName: c.attachment_name ?? undefined,
      createdAt: c.created_at,
      updatedAt: c.updated_at,
      messages: messagesByConv.get(c.id) ?? [],
    }));

    writeLocalConversations(userId, mapped);
    return { conversations: mapped, source: "supabase" };
  } catch {
    return { conversations: local, source: "local" };
  }
}

export async function persistNewConversation(
  conv: Conversation
): Promise<void> {
  const supabase = createClient();
  const { error } = await supabase.from("conversations").insert({
      id: conv.id,
      user_id: conv.userId,
      title: conv.title,
      context_text: conv.contextText ?? null,
      attachment_name: conv.attachmentName ?? null,
      created_at: conv.createdAt,
      updated_at: conv.updatedAt,
    });
  if (error) throw new Error(`Could not save conversation: ${error.message}`);
}

export async function persistConversationUpdate(
  conversationId: string,
  userId: string,
  updates: {
    title?: string;
    contextText?: string;
    attachmentName?: string;
    updatedAt?: string;
  }
): Promise<void> {
    const supabase = createClient();
    const payload: Record<string, string | null> = {};
    if (updates.title !== undefined) payload.title = updates.title;
    if (updates.contextText !== undefined)
      payload.context_text = updates.contextText;
    if (updates.attachmentName !== undefined)
      payload.attachment_name = updates.attachmentName;
    if (updates.updatedAt !== undefined) payload.updated_at = updates.updatedAt;

    const { error } = await supabase
      .from("conversations")
      .update(payload)
      .eq("id", conversationId)
      .eq("user_id", userId);
    if (error) throw new Error(`Could not update conversation: ${error.message}`);
}

export async function persistDeleteConversation(
  conversationId: string,
  userId: string
): Promise<void> {
    const supabase = createClient();
    const { error } = await supabase
      .from("conversations")
      .delete()
      .eq("id", conversationId)
      .eq("user_id", userId);
    if (error) throw new Error(`Could not delete conversation: ${error.message}`);
}

export async function persistMessages(
  userId: string,
  messages: ChatMessage[]
): Promise<void> {
  if (messages.length === 0) return;
  const supabase = createClient();
  const { error } = await supabase.from("messages").upsert(
      messages.map((m) => ({
        id: m.id,
        conversation_id: m.conversationId,
        user_id: userId,
        role: m.role,
        content: m.content,
        provider: m.provider ?? null,
        attachment_name: m.attachmentName ?? null,
        created_at: m.createdAt,
      }))
    , { onConflict: "id" });
  if (error) throw new Error(`Could not save chat messages: ${error.message}`);
}
