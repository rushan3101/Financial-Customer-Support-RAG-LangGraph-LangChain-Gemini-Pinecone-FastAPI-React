import { ArrowUpRight, Sparkles } from 'lucide-react';

const SUGGESTED_QUESTIONS: readonly string[] = [
  'What are the Fixed Deposit interest and maturity rules?',
  'What are the credit card fees and charges?',
  'How does personal loan foreclosure work?',
  'What documents are required for KYC?',
];

interface SuggestedQuestionsProps {
  onSelect: (question: string) => void;
  disabled: boolean;
}

export function SuggestedQuestions({ onSelect, disabled }: SuggestedQuestionsProps) {
  return (
    <div className="flex flex-col items-center px-4 py-6 text-center">
      <span className="flex h-12 w-12 items-center justify-center rounded-2xl bg-teal-50 text-teal-600 ring-1 ring-teal-500/15">
        <Sparkles className="h-6 w-6" />
      </span>

      <h3 className="mt-4 text-base font-bold text-navy-900">
        Hello! Welcome to FinBase Support.
      </h3>
      <p className="mt-1.5 max-w-xs text-xs leading-relaxed text-slate-600">
        I&apos;m your AI-powered financial assistant. Ask me anything about FinBase&apos;s
        financial products and services.
      </p>

      <div className="mt-6 grid w-full gap-2 text-left">
        {SUGGESTED_QUESTIONS.map((q) => (
          <button
            key={q}
            type="button"
            disabled={disabled}
            onClick={() => onSelect(q)}
            className="group flex items-center justify-between gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-xs font-medium text-slate-700 shadow-xs transition hover:border-teal-500/50 hover:bg-teal-50/50 hover:text-navy-900 disabled:opacity-50 cursor-pointer"
          >
            <span>{q}</span>
            <ArrowUpRight className="h-3.5 w-3.5 shrink-0 text-slate-400 transition group-hover:text-teal-600" />
          </button>
        ))}
      </div>
    </div>
  );
}
