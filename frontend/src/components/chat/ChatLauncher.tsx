import { MessageSquare, X } from 'lucide-react';

interface ChatLauncherProps {
  isOpen: boolean;
  onClick: () => void;
}

export function ChatLauncher({ isOpen, onClick }: ChatLauncherProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={isOpen ? 'Close FinBase Assistant' : 'Chat with FinBase Assistant'}
      title={isOpen ? 'Close assistant' : 'Chat with FinBase Assistant'}
      className="fixed right-5 bottom-5 z-50 flex h-14 w-14 items-center justify-center rounded-full bg-navy-900 text-white shadow-lg ring-1 ring-white/10 transition duration-200 hover:scale-105 hover:bg-navy-800 active:scale-95 cursor-pointer"
    >
      {isOpen ? (
        <X className="h-6 w-6" />
      ) : (
        <>
          <MessageSquare className="h-6 w-6" />
          <span
            className="absolute top-0.5 right-0.5 h-3.5 w-3.5 rounded-full border-2 border-white bg-emerald-500"
            aria-hidden="true"
          />
        </>
      )}
    </button>
  );
}
