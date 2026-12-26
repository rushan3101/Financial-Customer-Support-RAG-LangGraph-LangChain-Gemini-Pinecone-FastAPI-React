import { AlertCircle, Plus, X } from 'lucide-react';
import type { ApiError } from '../../types/api';

interface ErrorMessageProps {
  error: ApiError;
  onDismiss: () => void;
  onStartNewChat: () => void;
}

export function ErrorMessage({ error, onDismiss, onStartNewChat }: ErrorMessageProps) {
  return (
    <div
      role="alert"
      className="mx-3 mb-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-xs text-rose-800"
    >
      <div className="flex items-start gap-2">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" />
        <div className="flex-1">
          <p className="leading-relaxed">{error.message}</p>
          {error.isThreadExpired && (
            <button
              type="button"
              onClick={onStartNewChat}
              className="mt-2 inline-flex items-center gap-1 rounded-lg bg-rose-600 px-2.5 py-1 text-[11px] font-semibold text-white transition hover:bg-rose-700 cursor-pointer"
            >
              <Plus className="h-3 w-3" />
              Start New Chat
            </button>
          )}
        </div>
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss error"
          className="rounded p-0.5 text-rose-500 transition hover:bg-rose-100 hover:text-rose-700 cursor-pointer"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
    </div>
  );
}
