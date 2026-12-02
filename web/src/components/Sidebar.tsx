import { Cpu, Lock, MessageSquarePlus, Search, ShieldCheck, X } from 'lucide-react'
import type { Overview, Role } from '../lib/types'

interface Props {
  overview: Overview | null
  role: Role
  onRoleChange: (role: Role) => void
  onNewChat: () => void
  onExample: (q: string) => void
  busy: boolean
  open: boolean
  onClose: () => void
}

const ROLES: { value: Role; label: string; hint: string }[] = [
  { value: 'analyst', label: 'Analyst', hint: 'Governed metrics, charts and custom read-only SQL.' },
  { value: 'viewer', label: 'Viewer', hint: 'Governed metrics and charts only. Custom SQL is blocked.' },
]

export function Logo() {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-8" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#2563eb" />
        <rect x="8" y="17" width="4" height="8" rx="1.5" fill="#fff" />
        <rect x="14" y="12" width="4" height="13" rx="1.5" fill="#fff" fillOpacity={0.85} />
        <rect x="20" y="7" width="4" height="18" rx="1.5" fill="#fff" fillOpacity={0.7} />
      </svg>
      <div className="leading-tight">
        <div className="text-[15px] font-semibold tracking-tight text-white">InsightCrew</div>
        <div className="text-[11px] text-slate-400">Analytics assistant</div>
      </div>
    </div>
  )
}

export function Sidebar({ overview, role, onRoleChange, onNewChat, onExample, busy, open, onClose }: Props) {
  return (
    <>
      {open && <div className="fixed inset-0 z-30 bg-slate-900/40 backdrop-blur-sm lg:hidden" onClick={onClose} />}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col bg-slate-950 text-slate-300 transition-transform lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex items-center justify-between px-5 pt-5 pb-4">
          <Logo />
          <button onClick={onClose} className="rounded-md p-1 text-slate-400 hover:bg-white/5 lg:hidden" aria-label="Close menu">
            <X className="size-5" />
          </button>
        </div>

        <div className="px-3">
          <button
            onClick={onNewChat}
            className="flex w-full items-center gap-2 rounded-lg border border-white/10 bg-white/5 px-3 py-2 text-sm font-medium text-white transition hover:bg-white/10"
          >
            <MessageSquarePlus className="size-4" /> New conversation
          </button>
        </div>

        <div className="mt-6 px-5">
          <div className="text-[11px] font-semibold tracking-wider text-slate-500 uppercase">Access role</div>
          <div className="mt-2 grid grid-cols-2 gap-1 rounded-lg bg-white/5 p-1">
            {ROLES.map((r) => (
              <button
                key={r.value}
                onClick={() => onRoleChange(r.value)}
                className={`flex items-center justify-center gap-1.5 rounded-md py-1.5 text-[13px] font-medium transition ${
                  role === r.value ? 'bg-white text-slate-900 shadow' : 'text-slate-400 hover:text-white'
                }`}
              >
                {r.value === 'viewer' && <Lock className="size-3" />}
                {r.label}
              </button>
            ))}
          </div>
          <p className="mt-2 text-xs leading-relaxed text-slate-500">{ROLES.find((r) => r.value === role)!.hint}</p>
        </div>

        <div className="mt-6 min-h-0 flex-1 overflow-y-auto px-3">
          <div className="px-2 text-[11px] font-semibold tracking-wider text-slate-500 uppercase">Suggested questions</div>
          <ul className="mt-2 space-y-0.5">
            {overview?.examples.map((q) => (
              <li key={q}>
                <button
                  disabled={busy}
                  onClick={() => onExample(q)}
                  className="group flex w-full gap-2 rounded-lg px-2 py-2 text-left text-[13px] leading-snug text-slate-400 transition hover:bg-white/5 hover:text-white disabled:cursor-not-allowed disabled:opacity-50"
                >
                  <Search className="mt-0.5 size-3.5 shrink-0 text-slate-600 group-hover:text-slate-400" />
                  {q}
                </button>
              </li>
            ))}
          </ul>
        </div>

        <div className="space-y-2 border-t border-white/10 px-5 py-4 text-xs">
          <div className="flex items-center gap-2 text-slate-400">
            <ShieldCheck className="size-3.5 text-emerald-400" /> Read-only · PII protected
          </div>
          <div className="flex items-start gap-2 text-slate-500">
            <Cpu className="mt-0.5 size-3.5 shrink-0" />
            <div className="min-w-0">
              <div className="truncate font-mono text-[11px] text-slate-400" title={overview?.model}>
                {overview?.model ?? '…'}
              </div>
              {overview?.fallback_model && (
                <div className="truncate font-mono text-[11px]" title={overview.fallback_model}>
                  backup: {overview.fallback_model}
                </div>
              )}
            </div>
          </div>
        </div>
      </aside>
    </>
  )
}
