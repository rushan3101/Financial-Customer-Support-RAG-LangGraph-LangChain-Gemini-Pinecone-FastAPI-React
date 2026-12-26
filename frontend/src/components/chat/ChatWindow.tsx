import { useEffect, useRef, useState } from 'react';
import { useChat } from '../../hooks/useChat';
import { ChatHeader } from './ChatHeader';
import { ChatHistory } from './ChatHistory';
import { ChatInput } from './ChatInput';
import { ChatMessage } from './ChatMessage';
import { ErrorMessage } from './ErrorMessage';
import { ProcessingStatus } from './ProcessingStatus';
import { SuggestedQuestions } from './SuggestedQuestions';

export function ChatWindow() {
  const {
    threads,
    activeThreadId,
    messages,
    isOpen,
    isHistoryOpen,
    isLoading,
    isCreatingThread,
    backendOnline,
    processingStatus,
    error,
    closeChat,
    toggleHistory,
    closeHistory,
    startNewChat,
    selectThread,
    deleteSavedThread,
    clearCurrentChat,
    sendUserMessage,
    dismissError,
  } = useChat();

  const [confirmClearOpen, setConfirmClearOpen] = useState(false);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const shouldAutoScrollRef = useRef(true);

  const handleScroll = () => {
    const el = scrollContainerRef.current;
    if (!el) return;
    const distanceFromBottom = el.scrollHeight - el.scrollTop - el.clientHeight;
    shouldAutoScrollRef.current = distanceFromBottom < 80;
  };

  useEffect(() => {
    const el = scrollContainerRef.current;
    if (!el || !shouldAutoScrollRef.current) return;
    el.scrollTo({ top: el.scrollHeight, behavior: 'smooth' });
  }, [messages.length, processingStatus]);

  useEffect(() => {
    // Scroll to bottom when switching conversations or reopening the panel.
    if (isOpen && scrollContainerRef.current) {
      shouldAutoScrollRef.current = true;
      scrollContainerRef.current.scrollTop = scrollContainerRef.current.scrollHeight;
    }
  }, [isOpen, activeThreadId]);

  if (!isOpen) return null;

  const isBusy = isLoading || isCreatingThread;

  const handleConfirmClear = async () => {
    setConfirmClearOpen(false);
    await clearCurrentChat();
  };

  return (
    <section
      aria-label="FinBase Customer Support Assistant"
      className="fixed inset-2 z-40 flex flex-col overflow-hidden rounded-2xl border border-slate-200 bg-slate-50 shadow-2xl sm:inset-auto sm:right-5 sm:bottom-22 sm:h-[640px] sm:max-h-[calc(100vh-7rem)] sm:w-[420px]"
    >
      <ChatHeader
        backendOnline={backendOnline}
        isHistoryOpen={isHistoryOpen}
        hasMessages={messages.length > 0}
        disabled={isBusy}
        onNewChat={() => void startNewChat()}
        onToggleHistory={toggleHistory}
        onRequestClear={() => setConfirmClearOpen(true)}
        onClose={closeChat}
      />

      <div className="relative flex min-h-0 flex-1 flex-col">
        {isHistoryOpen && (
          <ChatHistory
            threads={threads}
            activeThreadId={activeThreadId}
            onSelect={selectThread}
            onDelete={(id) => void deleteSavedThread(id)}
            onNewChat={() => void startNewChat()}
            onClose={closeHistory}
          />
        )}

        {confirmClearOpen && (
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="clear-chat-title"
            className="absolute inset-0 z-30 flex items-center justify-center bg-navy-950/35 p-4 backdrop-blur-[1px]"
          >
            <div className="w-full max-w-xs rounded-2xl border border-slate-200 bg-white p-5 shadow-xl">
              <h3 id="clear-chat-title" className="text-sm font-bold text-navy-900">
                Clear current chat?
              </h3>
              <p className="mt-1.5 text-xs leading-relaxed text-slate-600">
                This will delete the current conversation and start a fresh thread. Your other
                saved chats will remain intact.
              </p>
              <div className="mt-4 flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={() => setConfirmClearOpen(false)}
                  className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:bg-slate-50 cursor-pointer"
                >
                  Cancel
                </button>
                <button
                  type="button"
                  onClick={() => void handleConfirmClear()}
                  className="rounded-lg bg-rose-600 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-rose-700 cursor-pointer"
                >
                  Clear Chat
                </button>
              </div>
            </div>
          </div>
        )}

        <div
          ref={scrollContainerRef}
          onScroll={handleScroll}
          className="chat-scroll flex-1 space-y-3.5 overflow-y-auto px-3 py-4"
        >
          {messages.length === 0 ? (
            <SuggestedQuestions onSelect={(q) => void sendUserMessage(q)} disabled={isBusy} />
          ) : (
            messages.map((msg) => <ChatMessage key={msg.id} message={msg} />)
          )}

          {isLoading && <ProcessingStatus status={processingStatus} />}
        </div>

        {error && (
          <ErrorMessage
            error={error}
            onDismiss={dismissError}
            onStartNewChat={() => void startNewChat()}
          />
        )}

        <ChatInput disabled={isBusy} onSend={sendUserMessage} />
      </div>
    </section>
  );
}
