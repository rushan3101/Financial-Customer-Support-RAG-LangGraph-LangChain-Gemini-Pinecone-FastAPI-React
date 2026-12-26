import { Clock, MessageSquare, Plus, Trash2, X } from 'lucide-react';
import type { Thread } from '../../types/chat';
import { formatRelativeTime } from '../../utils/storage';

interface ChatHistoryProps {
  threads: Thread[];
  activeThreadId: string | null;
  onSelect: (threadId: string) => void;
  onDelete: (threadId: string) => void;
  onNewChat: () => void;
  onClose: () => void;
}

export function ChatHistory({
  threads,
  activeThreadId,
  onSelect,
  onDelete,
  onNewChat,
  onClose,
}: ChatHistoryProps) {
  return (
    <div className="absolute inset-0 z-20 flex flex-col bg-white">
      <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
        <div>
          <h3 className="text-sm font-semibold text-navy-900">Chat History</h3>
          <p className="text-[11px] text-slate-500">Saved locally in your browser</p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close history"
          className="rounded-lg p-1.5 text-slate-500 transition hover:bg-slate-100 hover:text-navy-900 cursor-pointer"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <div className="border-b border-slate-100 p-3">
        <button
          type="button"
          onClick={onNewChat}
          className="flex w-full items-center justify-center gap-1.5 rounded-xl bg-navy-900 px-3 py-2 text-xs font-semibold text-white transition hover:bg-navy-800 cursor-pointer"
        >
          <Plus className="h-3.5 w-3.5" />
          New Chat
        </button>
      </div>

      <div className="chat-scroll flex-1 overflow-y-auto p-3">
        {threads.length === 0 ? (
          <div className="flex flex-col items-center justify-center py-12 text-center">
            <MessageSquare className="h-8 w-8 text-slate-300" />
            <p className="mt-2 text-xs font-medium text-slate-600">No conversations yet</p>
            <p className="mt-0.5 text-[11px] text-slate-400">
              Start a chat to see your history here.
            </p>
          </div>
        ) : (
          <ul className="space-y-1.5">
            {threads.map((thread) => {
              const isActive = thread.threadId === activeThreadId;
              return (
                <li key={thread.threadId}>
                  <div
                    className={`group flex w-full items-center gap-1 rounded-xl border px-3 py-2.5 transition ${
                      isActive
                        ? 'border-teal-500/40 bg-teal-50/70'
                        : 'border-slate-200/80 bg-white hover:border-slate-300 hover:bg-slate-50'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => onSelect(thread.threadId)}
                      className="flex min-w-0 flex-1 flex-col text-left cursor-pointer"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="truncate text-xs font-semibold text-navy-900">
                          {thread.title}
                        </span>
                        {thread.expired && (
                          <span className="shrink-0 rounded bg-amber-100 px-1.5 py-0.5 text-[9px] font-medium text-amber-800">
                            Expired
                          </span>
                        )}
                      </div>
                      <span className="mt-1 flex items-center gap-1 text-[10px] text-slate-500">
                        <Clock className="h-3 w-3" />
                        {formatRelativeTime(thread.updatedAt)} · {thread.messages.length} msg
                      </span>
                    </button>
                    <button
                      type="button"
                      onClick={() => onDelete(thread.threadId)}
                      aria-label={`Delete ${thread.title}`}
                      title="Delete conversation"
                      className="shrink-0 rounded-lg p-1.5 text-slate-400 opacity-70 transition hover:bg-rose-50 hover:text-rose-600 hover:opacity-100 cursor-pointer"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </div>
    </div>
  );
}
