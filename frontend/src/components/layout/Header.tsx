import { ShieldCheck } from 'lucide-react';

interface HeaderProps {
  onOpenSupport: () => void;
}

export function Header({ onOpenSupport }: HeaderProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-slate-200/80 bg-white/95 backdrop-blur-sm">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between px-4 sm:px-6 lg:px-8">
        <a href="#home" className="flex items-center gap-2.5 text-navy-900">
          <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 text-white shadow-sm">
            <ShieldCheck className="h-5 w-5 text-teal-400" />
          </span>
          <span className="text-xl font-bold tracking-tight">
            Fin<span className="text-teal-600">Base</span>
          </span>
        </a>

        <nav className="hidden items-center gap-8 md:flex" aria-label="Primary">
          <a href="#home" className="text-sm font-medium text-slate-600 transition hover:text-navy-900">
            Home
          </a>
          <a href="#products" className="text-sm font-medium text-slate-600 transition hover:text-navy-900">
            Products
          </a>
          <a href="#about" className="text-sm font-medium text-slate-600 transition hover:text-navy-900">
            About
          </a>
          <button
            type="button"
            onClick={onOpenSupport}
            className="text-sm font-medium text-slate-600 transition hover:text-navy-900 cursor-pointer"
          >
            Support
          </button>
        </nav>

        <div className="flex items-center gap-3">
          <button
            type="button"
            className="rounded-lg border border-navy-900/15 bg-navy-900 px-4 py-2 text-sm font-medium text-white shadow-sm transition hover:bg-navy-800 cursor-pointer"
          >
            Login
          </button>
        </div>
      </div>
    </header>
  );
}
