import { ArrowRight, CheckCircle2, MessageSquareText, Shield, TrendingUp } from 'lucide-react';

interface HeroProps {
  onOpenSupport: () => void;
}

export function Hero({ onOpenSupport }: HeroProps) {
  return (
    <section
      id="home"
      className="relative overflow-hidden border-b border-slate-200/70 bg-white"
    >
      <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 sm:px-6 sm:py-24 lg:grid-cols-12 lg:px-8">
        <div className="lg:col-span-7">
          <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-teal-600/20 bg-teal-50 px-3.5 py-1 text-xs font-medium text-teal-700">
            <span className="h-1.5 w-1.5 rounded-full bg-teal-500" />
            AI-powered customer support available 24/7
          </div>

          <h1 className="text-4xl font-extrabold tracking-tight text-navy-900 sm:text-5xl lg:text-[3.35rem] lg:leading-[1.08]">
            Financial services,
            <br />
            <span className="text-teal-600">made simpler.</span>
          </h1>

          <p className="mt-5 max-w-xl text-base leading-relaxed text-slate-600 sm:text-lg">
            Explore smarter financial solutions with FinBase. Get the information you need about
            financial products, services and account support.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-3.5">
            <a
              href="#products"
              className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-navy-800"
            >
              Explore Products
              <ArrowRight className="h-4 w-4" />
            </a>
            <button
              type="button"
              onClick={onOpenSupport}
              className="inline-flex items-center gap-2 rounded-xl border border-slate-300 bg-white px-6 py-3 text-sm font-semibold text-navy-900 transition hover:border-teal-500 hover:bg-teal-50/50 cursor-pointer"
            >
              <MessageSquareText className="h-4 w-4 text-teal-600" />
              Get Support
            </button>
          </div>
        </div>

        {/* Subtle abstract FinTech overview card */}
        <div className="lg:col-span-5">
          <div className="relative rounded-2xl border border-slate-200 bg-slate-50/80 p-6 shadow-sm">
            <div className="mb-5 flex items-center justify-between">
              <div>
                <p className="text-xs font-medium uppercase tracking-wider text-slate-500">
                  FinBase Overview
                </p>
                <p className="mt-1 text-lg font-bold text-navy-900">Your Financial Hub</p>
              </div>
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
                <TrendingUp className="h-5 w-5" />
              </span>
            </div>

            <div className="space-y-3">
              {[
                {
                  icon: Shield,
                  title: 'Verified Policy Answers',
                  desc: 'Responses grounded in official FinBase product documentation.',
                },
                {
                  icon: CheckCircle2,
                  title: 'Source Transparency',
                  desc: 'Every policy answer includes document and section references.',
                },
                {
                  icon: MessageSquareText,
                  title: 'Contextual Conversations',
                  desc: 'Ask follow-up questions naturally in one continuous thread.',
                },
              ].map((item) => (
                <div
                  key={item.title}
                  className="flex items-start gap-3.5 rounded-xl border border-slate-200/80 bg-white p-4"
                >
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-navy-900/5 text-navy-900">
                    <item.icon className="h-4.5 w-4.5 text-teal-600" />
                  </span>
                  <div>
                    <p className="text-sm font-semibold text-navy-900">{item.title}</p>
                    <p className="mt-0.5 text-xs leading-relaxed text-slate-600">{item.desc}</p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
