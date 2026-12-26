import type { Thread } from '../types/chat';

const STORAGE_KEY = 'finbase_chat_threads_v1';
const ACTIVE_THREAD_KEY = 'finbase_active_thread_id_v1';

export function loadThreads(): Thread[] {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    // Never restore empty placeholder threads from previous sessions.
    return (parsed as Thread[]).filter((t) => Array.isArray(t.messages) && t.messages.length > 0);
  } catch {
    return [];
  }
}

export function saveThreads(threads: Thread[]): void {
  try {
    // Only persist conversations that actually have messages.
    const nonEmpty = threads.filter((t) => t.messages.length > 0);
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(nonEmpty));
  } catch {
    // Ignore storage quota / privacy mode failures cleanly.
  }
}

export function loadActiveThreadId(): string | null {
  try {
    return window.localStorage.getItem(ACTIVE_THREAD_KEY);
  } catch {
    return null;
  }
}

export function saveActiveThreadId(threadId: string | null): void {
  try {
    if (threadId) {
      window.localStorage.setItem(ACTIVE_THREAD_KEY, threadId);
    } else {
      window.localStorage.removeItem(ACTIVE_THREAD_KEY);
    }
  } catch {
    // Ignore storage errors.
  }
}

export function buildConversationTitle(message: string): string {
  const cleaned = message.replace(/\s+/g, ' ').trim();
  if (!cleaned) return 'New Conversation';
  return cleaned.length > 44 ? `${cleaned.slice(0, 44).trimEnd()}…` : cleaned;
}

export function formatRelativeTime(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  const diffMs = Date.now() - date.getTime();
  const diffMin = Math.floor(diffMs / 60000);
  if (diffMin < 1) return 'Just now';
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return date.toLocaleDateString(undefined, { month: 'short', day: 'numeric' });
}

export function formatMessageTime(isoString: string): string {
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return '';
  return date.toLocaleTimeString(undefined, { hour: '2-digit', minute: '2-digit' });
}
