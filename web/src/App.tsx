import { CalendarRange, Menu } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { ChatMessage, ThinkingMessage } from './components/ChatMessage'
import { Composer } from './components/Composer'
import { EmptyState } from './components/EmptyState'
import { KpiCard, KpiSkeleton } from './components/KpiCard'
import { Sidebar } from './components/Sidebar'
import { getOverview, sendQuestion } from './lib/api'
import { formatMonth } from './lib/format'
import type { Message, Overview, Role } from './lib/types'

const newId = () => crypto.randomUUID()

export default function App() {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [overviewError, setOverviewError] = useState<string | null>(null)
  const [role, setRole] = useState<Role>('analyst')
  const [threadId, setThreadId] = useState(newId)
  const [messages, setMessages] = useState<Message[]>([])
  const [busy, setBusy] = useState(false)
  const [seconds, setSeconds] = useState(0)
  const [menuOpen, setMenuOpen] = useState(false)
  const scrollRef = useRef<HTMLDivElement>(null)
  const threadRef = useRef(threadId)
  threadRef.current = threadId

  useEffect(() => {
    getOverview()
      .then(setOverview)
      .catch((e: Error) => setOverviewError(e.message))
  }, [])

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [messages, busy])

  useEffect(() => {
    if (!busy) return
    setSeconds(0)
    const t = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(t)
  }, [busy])

  const send = useCallback(
    async (question: string) => {
      if (busy) return
      setMenuOpen(false)
      const thread = threadId
      setMessages((m) => [...m, { id: newId(), role: 'user', content: question }])
      setBusy(true)
      const started = performance.now()
      let reply: Message
      try {
        const r = await sendQuestion(thread, question, role)
        reply = { id: newId(), role: 'assistant', content: r.answer, agents: r.agents, artifacts: r.artifacts, error: r.error, elapsed: performance.now() - started }
      } catch (e) {
        reply = {
          id: newId(),
          role: 'assistant',
          content: 'Sorry, the server could not be reached. Is the API running on port 8000?',
          agents: [],
          artifacts: [],
          error: (e as Error).message,
          elapsed: performance.now() - started,
        }
      }
      // Drop the reply if the user started a new conversation meanwhile.
      if (threadRef.current === thread) setMessages((m) => [...m, reply])
      setBusy(false)
    },
    [busy, role, threadId],
  )

  const newChat = () => {
    setThreadId(newId())
    setMessages([])
    setBusy(false)
    setMenuOpen(false)
  }

  return (
    <div className="flex h-full">
      <Sidebar
        overview={overview}
        role={role}
        onRoleChange={setRole}
        onNewChat={newChat}
        onExample={send}
        busy={busy}
        open={menuOpen}
        onClose={() => setMenuOpen(false)}
      />

      <main className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-4 border-b border-slate-200 bg-white/80 px-4 py-3 backdrop-blur sm:px-8">
          <div className="flex items-center gap-3">
            <button onClick={() => setMenuOpen(true)} className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100 lg:hidden" aria-label="Open menu">
              <Menu className="size-5" />
            </button>
            <div>
              <h1 className="text-[15px] font-semibold tracking-tight text-slate-900">{overview?.company ?? 'CloudDesk'} business data</h1>
              <p className="hidden text-xs text-slate-500 sm:block">Ask in plain English · answers come with the metric definition or SQL used</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {overview && (
              <span className="hidden items-center gap-1.5 rounded-full border border-slate-200 bg-white px-3 py-1 text-xs text-slate-600 md:flex">
                <CalendarRange className="size-3.5 text-slate-400" />
                {formatMonth(overview.first_month)} – {formatMonth(overview.latest_month)}
              </span>
            )}
            <span
              className={`rounded-full px-2.5 py-1 text-xs font-medium ${
                role === 'analyst' ? 'bg-blue-50 text-blue-700' : 'bg-slate-100 text-slate-600'
              }`}
            >
              {role === 'analyst' ? 'Analyst' : 'Viewer'}
            </span>
          </div>
        </header>

        <div ref={scrollRef} className="flex-1 overflow-y-auto">
          <div className="mx-auto max-w-5xl px-4 py-6 sm:px-8">
            <section>
              <div className="mb-3 flex items-baseline justify-between">
                <h2 className="text-[11px] font-semibold tracking-wider text-slate-400 uppercase">
                  Headline metrics{overview && ` · ${formatMonth(overview.latest_month)}`}
                </h2>
              </div>
              {overviewError ? (
                <div className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800">
                  Could not load metrics ({overviewError}). Start the API with <code className="font-mono">uv run uvicorn api.main:app --port 8000</code>.
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
                  {overview
                    ? overview.kpis.map((k) => <KpiCard key={k.key} kpi={k} previousMonth={overview.previous_month} />)
                    : Array.from({ length: 4 }, (_, i) => <KpiSkeleton key={i} />)}
                </div>
              )}
            </section>

            <section className="mx-auto mt-8 max-w-3xl space-y-6 pb-4">
              {messages.length === 0 && !busy ? (
                <EmptyState examples={overview?.examples ?? []} onExample={send} />
              ) : (
                messages.map((m) => <ChatMessage key={m.id} message={m} />)
              )}
              {busy && <ThinkingMessage seconds={seconds} />}
            </section>
          </div>
        </div>

        <div className="border-t border-slate-200/70 bg-gradient-to-t from-slate-50 via-slate-50 to-slate-50/80 px-4 pt-3 pb-4 sm:px-8">
          <div className="mx-auto max-w-3xl">
            <Composer onSend={send} busy={busy} />
            <p className="mt-2 text-center text-[11px] text-slate-400">
              AI-generated answers. Check the calculation behind each one before you rely on it.
            </p>
          </div>
        </div>
      </main>
    </div>
  )
}
