import { Check, ChevronDown, Copy, Database, Sigma } from 'lucide-react'
import { useState } from 'react'
import { formatMetric, formatMonth, label } from '../lib/format'
import type { Artifact } from '../lib/types'
import { ResultTable } from './DataChart'

type EvidenceArtifact = Exclude<Artifact, { kind: 'blocked' }>

function describe(a: EvidenceArtifact): string {
  switch (a.kind) {
    case 'metric':
      return `${label(a.metric)} for ${formatMonth(a.month)} = ${formatMetric(a.metric, a.value)}`
    case 'trend':
      return `${label(a.metric)} by month (${a.rows.length} months)`
    case 'breakdown':
      return `${label(a.metric)} by ${label(a.dimension).toLowerCase()} for ${formatMonth(a.month)}`
    case 'chart':
      return `Chart of ${label(a.y)} by ${label(a.x).toLowerCase()}`
    case 'sql':
      return `Read-only query · ${a.row_count} row${a.row_count === 1 ? '' : 's'}${a.truncated ? ' (truncated)' : ''}`
  }
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false)
  return (
    <button
      onClick={() => {
        navigator.clipboard.writeText(text)
        setCopied(true)
        setTimeout(() => setCopied(false), 1500)
      }}
      className="flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium text-slate-400 transition hover:bg-white/10 hover:text-white"
    >
      {copied ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
      {copied ? 'Copied' : 'Copy'}
    </button>
  )
}

export function Evidence({ artifacts }: { artifacts: Artifact[] }) {
  const items = artifacts.filter((a): a is EvidenceArtifact => a.kind !== 'blocked')
  const [open, setOpen] = useState(false)
  if (!items.length) return null

  return (
    <div className="rounded-xl border border-slate-200 bg-white">
      <button
        onClick={() => setOpen(!open)}
        className="flex w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-[13px] font-medium text-slate-700 hover:bg-slate-50"
        aria-expanded={open}
      >
        <span className="flex items-center gap-2">
          <Sigma className="size-4 text-slate-400" />
          How this was calculated
          <span className="rounded-full bg-slate-100 px-1.5 text-[11px] font-semibold text-slate-500">{items.length}</span>
        </span>
        <ChevronDown className={`size-4 text-slate-400 transition ${open ? 'rotate-180' : ''}`} />
      </button>

      {open && (
        <ol className="space-y-3 border-t border-slate-100 p-4">
          {items.map((a, i) => (
            <li key={i} className="flex gap-3">
              <div className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500">
                {a.kind === 'sql' ? <Database className="size-3.5" /> : <Sigma className="size-3.5" />}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px]">
                  <span className="font-medium text-slate-900">{describe(a)}</span>
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold tracking-wide text-slate-500 uppercase">
                    {a.kind === 'sql' ? 'Custom SQL' : 'Governed metric'}
                  </span>
                  <span className="text-[11px] text-slate-400">via {a.agent}</span>
                </div>

                {a.kind === 'sql' ? (
                  <div className="mt-2 space-y-2">
                    <div className="overflow-hidden rounded-lg bg-slate-900">
                      <div className="flex items-center justify-between border-b border-white/10 px-3 py-1">
                        <span className="font-mono text-[11px] text-slate-400">sql</span>
                        <CopyButton text={a.query} />
                      </div>
                      <pre className="overflow-x-auto px-3 py-2.5 font-mono text-[12px] leading-relaxed whitespace-pre-wrap text-slate-100">
                        {a.query}
                      </pre>
                    </div>
                    {a.rows?.length > 0 && (
                      <div className="overflow-hidden rounded-lg border border-slate-200">
                        <ResultTable columns={a.columns} rows={a.rows} maxHeight={240} />
                      </div>
                    )}
                  </div>
                ) : (
                  <p className="mt-1 text-[13px] leading-relaxed text-slate-500">{a.definition}</p>
                )}

                {a.kind === 'breakdown' && (
                  <div className="mt-2 overflow-hidden rounded-lg border border-slate-200">
                    <ResultTable
                      columns={[label(a.dimension), label(a.metric)]}
                      rows={a.rows.map(([k, v]) => [k, formatMetric(a.metric, v)])}
                      maxHeight={200}
                    />
                  </div>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
    </div>
  )
}
