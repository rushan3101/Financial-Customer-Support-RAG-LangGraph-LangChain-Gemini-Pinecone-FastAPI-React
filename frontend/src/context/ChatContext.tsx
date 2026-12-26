import { createContext, useCallback, useEffect, useRef, useState } from 'react';
import type { ReactNode } from 'react';
import { createThread, deleteThread, healthCheck, normalizeApiError, sendMessage } from '../services/api';
import type { ApiError } from '../types/api';
import type { ChatMessage, ProcessingStatusText, Thread } from '../types/chat';
import {
  buildConversationTitle,
  loadActiveThreadId,
  loadThreads,
  saveActiveThreadId,
  saveThreads,
} from '../utils/storage';

export interface ChatContextValue {
  threads: Thread[];
  activeThreadId: string | null;
  activeThread: Thread | null;
  messages: ChatMessage[];
  isOpen: boolean;
  isHistoryOpen: boolean;
  isLoading: boolean;
  isCreatingThread: boolean;
  backendOnline: boolean | null;
  processingStatus: ProcessingStatusText;
  error: ApiError | null;
  openChat: () => void;
  closeChat: () => void;
  toggleChat: () => void;
  toggleHistory: () => void;
  closeHistory: () => void;
  startNewChat: () => Promise<void>;
  selectThread: (threadId: string) => void;
  deleteSavedThread: (threadId: string) => Promise<void>;
  clearCurrentChat: () => Promise<void>;
  sendUserMessage: (text: string) => Promise<void>;
  dismissError: () => void;
}

export const ChatContext = createContext<ChatContextValue | null>(null);

function makeMessageId(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  return `msg_${Date.now()}_${Math.random().toString(36).slice(2, 9)}`;
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const [threads, setThreads] = useState<Thread[]>(() => loadThreads());
  const [activeThreadId, setActiveThreadId] = useState<string | null>(() => {
    const savedActive = loadActiveThreadId();
    const initialThreads = loadThreads();
    if (savedActive && initialThreads.some((t) => t.threadId === savedActive)) {
      return savedActive;
    }
    return initialThreads[0]?.threadId ?? null;
  });

  const [isOpen, setIsOpen] = useState(false);
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isCreatingThread, setIsCreatingThread] = useState(false);
  const [backendOnline, setBackendOnline] = useState<boolean | null>(null);
  const [processingStatus, setProcessingStatus] = useState<ProcessingStatusText>(null);
  const [error, setError] = useState<ApiError | null>(null);

  // Guard against stale responses updating the UI if the user switches threads mid-request.
  const activeThreadIdRef = useRef<string | null>(activeThreadId);
  const inFlightRef = useRef(false);

  useEffect(() => {
    activeThreadIdRef.current = activeThreadId;
    saveActiveThreadId(activeThreadId);
  }, [activeThreadId]);

  useEffect(() => {
    saveThreads(threads);
  }, [threads]);

  // Check backend health once on mount (lightweight GET /health).
  useEffect(() => {
    let cancelled = false;
    healthCheck()
      .then((res) => {
        if (!cancelled) setBackendOnline(res.status === 'healthy');
      })
      .catch(() => {
        if (!cancelled) setBackendOnline(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const activeThread = threads.find((t) => t.threadId === activeThreadId) ?? null;
  const messages = activeThread?.messages ?? [];

  const ensureThread = useCallback(async (): Promise<string> => {
    setIsCreatingThread(true);
    try {
      const res = await createThread();
      const now = new Date().toISOString();
      const newThread: Thread = {
        threadId: res.thread_id,
        title: 'New Conversation',
        messages: [],
        createdAt: now,
        updatedAt: now,
      };
      setThreads((prev) => [newThread, ...prev]);
      setActiveThreadId(res.thread_id);
      setBackendOnline(true);
      setError(null);
      return res.thread_id;
    } finally {
      setIsCreatingThread(false);
    }
  }, []);

  const openChat = useCallback(() => {
    setIsOpen(true);
  }, []);

  const closeChat = useCallback(() => {
    setIsOpen(false);
    setIsHistoryOpen(false);
  }, []);

  const toggleChat = useCallback(() => {
    setIsOpen((prev) => {
      if (prev) setIsHistoryOpen(false);
      return !prev;
    });
  }, []);

  const toggleHistory = useCallback(() => {
    setIsHistoryOpen((prev) => !prev);
  }, []);

  const closeHistory = useCallback(() => {
    setIsHistoryOpen(false);
  }, []);

  const dismissError = useCallback(() => {
    setError(null);
  }, []);

  const startNewChat = useCallback(async () => {
    setError(null);
    setIsHistoryOpen(false);

    // If the active thread is empty and still valid, stay on it instead of creating another blank chat.
    const currentId = activeThreadIdRef.current;
    const currentThread = threads.find((t) => t.threadId === currentId);
    if (currentThread && currentThread.messages.length === 0 && !currentThread.expired) {
      return;
    }

    // Reuse any other existing valid empty thread instead of piling up empty conversations.
    const existingEmpty = threads.find((t) => t.messages.length === 0 && !t.expired);
    if (existingEmpty) {
      setActiveThreadId(existingEmpty.threadId);
      return;
    }

    try {
      await ensureThread();
    } catch (err) {
      const normalized = normalizeApiError(err);
      setBackendOnline(normalized.isNetworkError ? false : backendOnline);
      setError(normalized);
    }
  }, [backendOnline, ensureThread, threads]);

  const selectThread = useCallback((threadId: string) => {
    setActiveThreadId(threadId);
    setIsHistoryOpen(false);
    setError(null);
  }, []);

  const deleteSavedThread = useCallback(async (threadId: string) => {
    try {
      await deleteThread(threadId);
    } catch (err) {
      const normalized = normalizeApiError(err);
      // Still remove locally if backend already forgot the thread (e.g., after restart).
      if (!normalized.isThreadExpired && normalized.status !== 404 && !normalized.isNetworkError) {
        setError(normalized);
        return;
      }
    }
    setThreads((prev) => {
      const remaining = prev.filter((t) => t.threadId !== threadId);
      if (activeThreadIdRef.current === threadId) {
        setActiveThreadId(remaining[0]?.threadId ?? null);
      }
      return remaining;
    });
  }, []);

  const clearCurrentChat = useCallback(async () => {
    const currentId = activeThreadIdRef.current;
    setError(null);
    setIsHistoryOpen(false);

    if (currentId) {
      try {
        await deleteThread(currentId);
      } catch (err) {
        const normalized = normalizeApiError(err);
        // If backend says 404 (already deleted/restarted), still clear locally and start fresh.
        if (!normalized.isThreadExpired && normalized.status !== 404) {
          setError(normalized);
          return;
        }
      }
      setThreads((prev) => prev.filter((t) => t.threadId !== currentId));
      setActiveThreadId(null);
    }

    try {
      await ensureThread();
    } catch (err) {
      setError(normalizeApiError(err));
    }
  }, [ensureThread]);

  const appendMessageToThread = useCallback((threadId: string, msg: ChatMessage, titleIfFirst?: string) => {
    setThreads((prev) =>
      prev.map((t) => {
        if (t.threadId !== threadId) return t;
        const shouldSetTitle = t.messages.length === 0 && titleIfFirst;
        return {
          ...t,
          title: shouldSetTitle ? buildConversationTitle(titleIfFirst) : t.title,
          messages: [...t.messages, msg],
          updatedAt: msg.timestamp,
        };
      })
    );
  }, []);

  const sendUserMessage = useCallback(
    async (rawText: string) => {
      const trimmed = rawText.trim();
      if (!trimmed || inFlightRef.current) return;

      inFlightRef.current = true;
      setError(null);
      setIsHistoryOpen(false);

      let targetThreadId = activeThreadIdRef.current;

      try {
        if (!targetThreadId) {
          targetThreadId = await ensureThread();
        }
      } catch (err) {
        const normalized = normalizeApiError(err);
        if (normalized.isNetworkError) setBackendOnline(false);
        setError(normalized);
        inFlightRef.current = false;
        return;
      }

      const now = new Date().toISOString();
      const userMsg: ChatMessage = {
        id: makeMessageId(),
        role: 'user',
        content: trimmed,
        timestamp: now,
      };
      appendMessageToThread(targetThreadId, userMsg, trimmed);

      setIsLoading(true);
      setProcessingStatus('Processing your question...');

      try {
        const response = await sendMessage(targetThreadId, trimmed);
        setBackendOnline(true);

        const assistantContent = response.answer.trim()
          ? response.answer
          : 'I could not generate an answer for that question. Please try rephrasing it.';

        const assistantMsg: ChatMessage = {
          id: makeMessageId(),
          role: 'assistant',
          content: assistantContent,
          timestamp: new Date().toISOString(),
          sources: response.sources ?? [],
        };
        appendMessageToThread(targetThreadId, assistantMsg);
      } catch (err) {
        const normalized = normalizeApiError(err);
        if (normalized.isNetworkError) setBackendOnline(false);
        if (normalized.isThreadExpired) {
          setThreads((prev) =>
            prev.map((t) => (t.threadId === targetThreadId ? { ...t, expired: true } : t))
          );
        }
        // Only surface the error banner if the user is still viewing this thread.
        if (activeThreadIdRef.current === targetThreadId) {
          setError(normalized);
        }
      } finally {
        inFlightRef.current = false;
        setIsLoading(false);
        setProcessingStatus(null);
      }
    },
    [appendMessageToThread, ensureThread]
  );

  return (
    <ChatContext.Provider
      value={{
        threads,
        activeThreadId,
        activeThread,
        messages,
        isOpen,
        isHistoryOpen,
        isLoading,
        isCreatingThread,
        backendOnline,
        processingStatus,
        error,
        openChat,
        closeChat,
        toggleChat,
        toggleHistory,
        closeHistory,
        startNewChat,
        selectThread,
        deleteSavedThread,
        clearCurrentChat,
        sendUserMessage,
        dismissError,
      }}
    >
      {children}
    </ChatContext.Provider>
  );
}
