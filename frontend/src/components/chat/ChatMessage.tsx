import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { Sparkles } from 'lucide-react';
import type { ChatMessage as ChatMessageType } from '../../types/chat';
import { formatMessageTime } from '../../utils/storage';
import { SourceReferences } from './SourceReferences';

interface ChatMessageProps {
  message: ChatMessageType;
}

export function ChatMessage({ message }: ChatMessageProps) {
  const isUser = message.role === 'user';
  const timeLabel = formatMessageTime(message.timestamp);

  if (isUser) {
    return (
      <div className="flex flex-col items-end px-1">
        <div className="max-w-[85%] rounded-2xl rounded-tr-sm bg-navy-900 px-3.5 py-2.5 text-xs leading-relaxed text-white shadow-xs sm:text-[13px]">
          <p className="whitespace-pre-wrap break-words">{message.content}</p>
        </div>
        {timeLabel && <span className="mt-1 px-1 text-[10px] text-slate-400">{timeLabel}</span>}
      </div>
    );
  }

  return (
    <div className="flex items-start gap-2.5 px-1">
      <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-teal-50 text-teal-600 ring-1 ring-teal-500/15">
        <Sparkles className="h-3.5 w-3.5" />
      </span>
      <div className="min-w-0 max-w-[88%] flex-1">
        <div className="rounded-2xl rounded-tl-sm border border-slate-200 bg-white px-3.5 py-2.5 text-xs shadow-xs sm:text-[13px]">
          <div className="markdown-body break-words">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
          </div>
          {message.sources && message.sources.length > 0 && (
            <SourceReferences sources={message.sources} />
          )}
        </div>
        {timeLabel && <span className="mt-1 block px-1 text-[10px] text-slate-400">{timeLabel}</span>}
      </div>
    </div>
  );
}
