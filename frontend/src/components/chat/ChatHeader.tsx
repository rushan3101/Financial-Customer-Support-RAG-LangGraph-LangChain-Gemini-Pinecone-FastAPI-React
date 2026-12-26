import { History, Minimize2, Sparkles, SquarePen, Trash2 } from 'lucide-react';

interface ChatHeaderProps {
  backendOnline: boolean | null;
  isHistoryOpen: boolean;
  hasMessages: boolean;
  disabled: boolean;
  onNewChat: () => void;
  onToggleHistory: () => void;
  onRequestClear: () => void;
  onClose: () => void;
}

export function ChatHeader({
  backendOnline,
  isHistoryOpen,
  hasMessages,
  disabled,
  onNewChat,
  onToggleHistory,
  onRequestClear,
  onClose,
}: ChatHeaderProps) {
  const statusLabel =
    backendOnline === false ? 'Offline' : backendOnline === true ? 'Online' : 'Connecting...';
  const statusDotClass =
    backendOnline === false
      ? 'bg-rose-400'
      : backendOnline === true
        ? 'bg-emerald-400'
        : 'bg-amber-300';

  return (
    <div className="flex shrink-0 items-center justify-between border-b border-navy-800 bg-navy-900 px-4 py-3 text-white">
      <div className="flex items-center gap-2.5">
        <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-500/20 text-teal-300 ring-1 ring-teal-400/30">
          <Sparkles className="h-4.5 w-4.5" />
        </span>
        <div>
          <h2 className="text-sm font-semibold leading-tight">FinBase Assistant</h2>
          <p className="mt-0.5 flex items-center gap-1.5 text-[11px] text-slate-300">
            <span className={`h-1.5 w-1.5 rounded-full ${statusDotClass}`} />
            {statusLabel}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={onNewChat}
          disabled={disabled}
          title="New Chat"
          aria-label="New Chat"
          className="rounded-lg p-1.5 text-slate-200 transition hover:bg-white/10 hover:text-white disabled:opacity-40 cursor-pointer"
        >
          <SquarePen className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onToggleHistory}
          title="Chat History"
          aria-label="Chat History"
          className={`rounded-lg p-1.5 transition cursor-pointer ${
            isHistoryOpen
              ? 'bg-teal-500/25 text-teal-200'
              : 'text-slate-200 hover:bg-white/10 hover:text-white'
          }`}
        >
          <History className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onRequestClear}
          disabled={disabled || !hasMessages}
          title="Clear Chat"
          aria-label="Clear Chat"
          className="rounded-lg p-1.5 text-slate-200 transition hover:bg-rose-500/20 hover:text-rose-200 disabled:opacity-35 cursor-pointer"
        >
          <Trash2 className="h-4 w-4" />
        </button>
        <button
          type="button"
          onClick={onClose}
          title="Minimize"
          aria-label="Minimize assistant"
          className="rounded-lg p-1.5 text-slate-200 transition hover:bg-white/10 hover:text-white cursor-pointer"
        >
          <Minimize2 className="h-4 w-4" />
        </button>
      </div>
    </div>
  );
}
