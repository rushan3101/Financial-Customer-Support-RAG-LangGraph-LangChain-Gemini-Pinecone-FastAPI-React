import type { SourceCitation } from './api';

export type MessageRole = 'user' | 'assistant';

export interface ChatMessage {
  id: string;
  role: MessageRole;
  content: string;
  timestamp: string;
  sources?: SourceCitation[];
  isError?: boolean;
}

export interface Thread {
  threadId: string;
  title: string;
  messages: ChatMessage[];
  createdAt: string;
  updatedAt: string;
  expired?: boolean;
}

/** Honest generic status values (backend does not currently emit SSE/node-level events). */
export type ProcessingStatusText =
  | 'Processing your question...'
  | 'Preparing your answer...'
  | null;
