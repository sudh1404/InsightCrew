import { AlertTriangle, ChevronDown, ShieldAlert, Sparkles } from 'lucide-react'
import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import type { Message } from '../lib/types'
import { DataChart } from './DataChart'
import { Evidence } from './Evidence'

const AGENT_STYLES: Record<string, string> = {
  'KPI agent': 'bg-blue-50 text-blue-700 ring-blue-200',
  'SQL agent': 'bg-violet-50 text-violet-700 ring-violet-200',
  'Report agent': 'bg-teal-50 text-teal-700 ring-teal-200',
  'Explainer agent': 'bg-orange-50 text-orange-700 ring-orange-200',
}

function AssistantAvatar() {
  return (
    <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-blue-600 to-indigo-700 text-white shadow-sm">
      <Sparkles className="size-4" />
    </div>
  )
}

export function ChatMessage({ message }: { message: Message }) {
  if (message.role === 'user') {
    return (
      <div className="animate-rise flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-slate-900 px-4 py-2.5 text-[15px] leading-relaxed text-white shadow-sm">
          {message.content}
        </div>
      </div>
    )
  }

  const charts = message.artifacts.filter((a) => a.kind === 'chart')
  const blocked = message.artifacts.filter((a) => a.kind === 'blocked')

  return (
    <div className="animate-rise flex gap-3">
      <AssistantAvatar />
      <div className="min-w-0 flex-1 space-y-3">
        <div className="flex flex-wrap items-center gap-2 pt-1 text-[13px]">
          <span className="font-semibold text-slate-900">InsightCrew</span>
          {message.agents.map((agent) => (
            <span
              key={agent}
              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ring-1 ring-inset ${AGENT_STYLES[agent] ?? 'bg-slate-50 text-slate-600 ring-slate-200'}`}
            >
              {agent}
            </span>
          ))}
          <span className="text-[11px] text-slate-400">{(message.elapsed / 1000).toFixed(1)}s</span>
        </div>

        <div className="prose prose-slate prose-sm max-w-none text-[15px] leading-relaxed prose-headings:font-semibold prose-strong:text-slate-900 prose-table:text-[13px] prose-th:bg-slate-50 prose-th:px-3 prose-td:px-3 prose-code:rounded prose-code:bg-slate-100 prose-code:px-1 prose-code:py-0.5 prose-code:font-normal prose-code:before:content-none prose-code:after:content-none">
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
        </div>

        {blocked.map((a, i) => (
          <div key={i} className="flex gap-3 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3">
            <ShieldAlert className="mt-0.5 size-4 shrink-0 text-amber-600" />
            <div className="text-[13px]">
              <div className="font-semibold text-amber-900">Blocked by guardrail · {a.agent}</div>
              <div className="mt-0.5 text-amber-800">
                {a.reason === 'role'
                  ? 'Custom SQL is limited to the Analyst role. Switch roles or ask about a governed metric.'
                  : a.reason}
              </div>
            </div>
          </div>
        ))}

        {charts.map((c, i) => (
          <DataChart key={i} title={c.title} chartType={c.chart_type} x={c.x} y={c.y} rows={c.rows} />
        ))}

        <Evidence artifacts={message.artifacts} />

        {message.error && <ErrorDetails error={message.error} />}
      </div>
    </div>
  )
}

function ErrorDetails({ error }: { error: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="rounded-xl border border-rose-200 bg-rose-50 text-[13px]">
      <button onClick={() => setOpen(!open)} className="flex w-full items-center justify-between px-4 py-2.5 text-rose-800">
        <span className="flex items-center gap-2 font-medium">
          <AlertTriangle className="size-4" /> Error details
        </span>
        <ChevronDown className={`size-4 transition ${open ? 'rotate-180' : ''}`} />
      </button>
      {open && (
        <pre className="overflow-x-auto border-t border-rose-200 px-4 py-3 font-mono text-[12px] whitespace-pre-wrap text-rose-900">
          {error}
        </pre>
      )}
    </div>
  )
}

export function ThinkingMessage({ seconds }: { seconds: number }) {
  return (
    <div className="animate-rise flex gap-3">
      <AssistantAvatar />
      <div className="flex items-center gap-3 pt-1.5">
        <div className="flex gap-1">
          {[0, 1, 2].map((i) => (
            <span key={i} className="typing-dot size-1.5 rounded-full bg-blue-600" style={{ animationDelay: `${i * 0.15}s` }} />
          ))}
        </div>
        <span className="text-[13px] text-slate-500">
          The crew is analysing your question<span className="ml-2 text-slate-400 tabular-nums">{seconds}s</span>
        </span>
      </div>
    </div>
  )
}
