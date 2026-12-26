import { CreditCard, Landmark, ShieldCheck, Wallet } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';

interface ProductItem {
  title: string;
  icon: LucideIcon;
  points: string[];
  description: string;
}

const PRODUCTS: ProductItem[] = [
  {
    title: 'Fixed Deposits',
    icon: Landmark,
    description: 'Clear guidance on deposit terms, tenure options, and withdrawal rules.',
    points: ['Interest rates and maturity', 'Deposit information'],
  },
  {
    title: 'Credit Cards',
    icon: CreditCard,
    description: 'Understand card tiers, billing cycles, and everyday card benefits.',
    points: ['Fees and charges', 'Rewards and benefits'],
  },
  {
    title: 'Personal Loans',
    icon: Wallet,
    description: 'Review eligibility overview, repayment schedules, and closure policies.',
    points: ['EMI and repayment', 'Foreclosure information'],
  },
  {
    title: 'KYC & Security',
    icon: ShieldCheck,
    description: 'Learn how verification works and how to keep your account protected.',
    points: ['Verification', 'Account security and fraud prevention'],
  },
];

export function ProductCards() {
  return (
    <section id="products" className="py-16 sm:py-20">
      <div className="mx-auto max-w-6xl px-4 sm:px-6 lg:px-8">
        <div className="max-w-2xl">
          <p className="text-xs font-semibold uppercase tracking-wider text-teal-600">
            Financial Products
          </p>
          <h2 className="mt-2 text-3xl font-bold tracking-tight text-navy-900">
            Everything you need to know, in one place
          </h2>
          <p className="mt-3 text-slate-600">
            Explore FinBase product categories and ask our support assistant whenever you need
            detailed policy information.
          </p>
        </div>

        <div className="mt-10 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {PRODUCTS.map((product) => (
            <div
              key={product.title}
              className="group flex flex-col rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition duration-200 hover:-translate-y-1 hover:border-teal-500/40 hover:shadow-md"
            >
              <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-teal-50 text-teal-600 transition group-hover:bg-navy-900 group-hover:text-teal-400">
                <product.icon className="h-5 w-5" />
              </span>
              <h3 className="mt-5 text-lg font-semibold text-navy-900">{product.title}</h3>
              <p className="mt-2 text-sm leading-relaxed text-slate-600">{product.description}</p>
              <ul className="mt-4 space-y-2 border-t border-slate-100 pt-4 text-xs font-medium text-slate-700">
                {product.points.map((point) => (
                  <li key={point} className="flex items-center gap-2">
                    <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
                    {point}
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
