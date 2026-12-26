import { Sparkles } from 'lucide-react';
import type { ProcessingStatusText } from '../../types/chat';

interface ProcessingStatusProps {
  status: ProcessingStatusText;
}

export function ProcessingStatus({ status }: ProcessingStatusProps) {
  if (!status) return null;

  return (
    <div className="flex items-start gap-2.5 px-1">
      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-600 ring-1 ring-teal-500/15">
        <Sparkles className="h-3.5 w-3.5" />
      </span>
      <div className="inline-flex items-center gap-2 rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-3.5 py-2.5 text-xs font-medium text-slate-600 shadow-xs">
        <span>{status}</span>
        <span className="inline-flex items-center gap-1" aria-hidden="true">
          <span className="dot-pulse-1 h-1.5 w-1.5 rounded-full bg-teal-500" />
          <span className="dot-pulse-2 h-1.5 w-1.5 rounded-full bg-teal-500" />
          <span className="dot-pulse-3 h-1.5 w-1.5 rounded-full bg-teal-500" />
        </span>
      </div>
    </div>
  );
}
