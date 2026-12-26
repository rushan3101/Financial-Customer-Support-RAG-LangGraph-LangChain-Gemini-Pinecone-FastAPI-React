import { ShieldCheck } from 'lucide-react';

interface FooterProps {
  onOpenSupport: () => void;
}

export function Footer({ onOpenSupport }: FooterProps) {
  const year = new Date().getFullYear();

  return (
    <footer className="border-t border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-6 px-4 py-10 sm:flex-row sm:px-6 lg:px-8">
        <div className="flex items-center gap-2.5 text-navy-900">
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-navy-900 text-white">
            <ShieldCheck className="h-4 w-4 text-teal-400" />
          </span>
          <span className="text-lg font-bold tracking-tight">
            Fin<span className="text-teal-600">Base</span>
          </span>
        </div>

        <nav className="flex flex-wrap items-center justify-center gap-6 text-sm text-slate-600" aria-label="Footer">
          <a href="#home" className="transition hover:text-navy-900">
            Home
          </a>
          <a href="#products" className="transition hover:text-navy-900">
            Products
          </a>
          <a href="#about" className="transition hover:text-navy-900">
            About
          </a>
          <button
            type="button"
            onClick={onOpenSupport}
            className="transition hover:text-navy-900 cursor-pointer"
          >
            Support
          </button>
        </nav>

        <p className="text-xs text-slate-500">
          © {year} FinBase Technologies. All rights reserved.
        </p>
      </div>
    </footer>
  );
}
