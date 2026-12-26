import { MessageSquareText } from 'lucide-react';

interface SupportSectionProps {
  onOpenSupport: () => void;
}

export function SupportSection({ onOpenSupport }: SupportSectionProps) {
  return (
    <section id="about" className="pb-16 sm:pb-24">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="flex flex-col items-start justify-between gap-6 rounded-2xl bg-navy-900 px-6 py-10 text-white shadow-sm sm:flex-row sm:items-center sm:px-10 sm:py-12">
          <div className="max-w-xl">
            <h2 className="text-2xl font-bold tracking-tight sm:text-3xl">
              Need help with FinBase?
            </h2>
            <p className="mt-2.5 text-sm leading-relaxed text-slate-300 sm:text-base">
              Our AI-powered support assistant can help you understand FinBase&apos;s financial
              products, services and policies.
            </p>
          </div>
          <button
            type="button"
            onClick={onOpenSupport}
            className="inline-flex shrink-0 items-center gap-2 rounded-xl bg-teal-500 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-600 cursor-pointer"
          >
            <MessageSquareText className="h-4 w-4" />
            Open Assistant
          </button>
        </div>
      </div>
    </section>
  );
}
