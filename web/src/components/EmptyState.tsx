import { ArrowRight, BarChart3, Database, Gauge, Search } from 'lucide-react'

const AGENTS = [
  {
    icon: Gauge,
    name: 'KPI agent',
    tone: 'bg-blue-50 text-blue-700',
    text: 'Revenue, orders, late deliveries, review scores and more, one governed definition each.',
  },
  {
    icon: Database,
    name: 'SQL agent',
    tone: 'bg-violet-50 text-violet-700',
    text: 'Ad-hoc questions answered with guarded, read-only SQL you can inspect.',
  },
  {
    icon: BarChart3,
    name: 'Report agent',
    tone: 'bg-teal-50 text-teal-700',
    text: 'Trend and comparison charts with a short written summary.',
  },
  {
    icon: Search,
    name: 'Explainer agent',
    tone: 'bg-amber-50 text-amber-700',
    text: 'Why a number moved: an exact waterfall plus the segments that drove it.',
  },
]

export function EmptyState({ examples, onExample }: { examples: string[]; onExample: (q: string) => void }) {
  return (
    <div className="animate-rise mx-auto max-w-3xl py-6">
      <h2 className="text-xl font-semibold tracking-tight text-slate-900">What would you like to know?</h2>
      <p className="mt-1 text-[15px] text-slate-500">
        A supervisor agent routes each question to the right specialist. Every answer shows the metric definition or
        SQL behind it. The data is real: about 100,000 orders from Olist, a Brazilian marketplace (2016-2018).
      </p>

      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {AGENTS.map(({ icon: Icon, name, tone, text }) => (
          <div key={name} className="rounded-xl border border-slate-200 bg-white p-4">
            <div className={`flex size-8 items-center justify-center rounded-lg ${tone}`}>
              <Icon className="size-4" />
            </div>
            <div className="mt-3 text-sm font-semibold text-slate-900">{name}</div>
            <p className="mt-1 text-[13px] leading-relaxed text-slate-500">{text}</p>
          </div>
        ))}
      </div>

      <div className="mt-8 text-[11px] font-semibold tracking-wider text-slate-400 uppercase">Try asking</div>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        {examples.slice(0, 4).map((q) => (
          <button
            key={q}
            onClick={() => onExample(q)}
            className="group flex items-center justify-between gap-3 rounded-xl border border-slate-200 bg-white px-4 py-3 text-left text-[13px] text-slate-700 transition hover:border-blue-300 hover:bg-blue-50/40"
          >
            {q}
            <ArrowRight className="size-4 shrink-0 text-slate-300 transition group-hover:translate-x-0.5 group-hover:text-blue-600" />
          </button>
        ))}
      </div>
    </div>
  )
}
