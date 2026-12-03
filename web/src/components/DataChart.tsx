import { BarChart3, Table2 } from 'lucide-react'
import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { formatMetric, formatMonth, formatOf, isMonth, label } from '../lib/format'
import type { Row } from '../lib/types'

interface Props {
  title: string
  chartType: 'line' | 'bar' | 'waterfall'
  x: string
  y: string
  rows: Row[]
}

const AXIS = { fontSize: 11, fill: '#64748b' }
const WATERFALL_COLORS = { total: 'var(--color-series-1)', up: '#059669', down: '#e11d48' }

type WaterfallPoint = { key: string; base: number; bar: number; change: number; kind: 'total' | 'up' | 'down' }

/** Turn [label, value] rows into floating bars: first and last rows are totals, the rest are +/- changes. */
function toWaterfall(rows: Row[]): WaterfallPoint[] {
  let running = 0
  return rows.map(([key, raw], i) => {
    const value = raw ?? 0
    if (i === 0 || i === rows.length - 1) {
      running = value
      return { key, base: 0, bar: value, change: value, kind: 'total' }
    }
    const point: WaterfallPoint =
      value >= 0
        ? { key, base: running, bar: value, change: value, kind: 'up' }
        : { key, base: running + value, bar: -value, change: value, kind: 'down' }
    running += value
    return point
  })
}

export function DataChart({ title, chartType, x, y, rows }: Props) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  const data = rows.map(([k, v]) => ({ key: k, value: v }))
  const fmtKey = (k: string) => (isMonth(k) ? formatMonth(k, true) : k)
  const horizontal = chartType === 'bar' && data.length > 6

  const tooltip = (
    <Tooltip
      cursor={chartType === 'line' ? { stroke: '#94a3b8', strokeDasharray: '3 3' } : { fill: '#f1f5f9' }}
      content={({ active, payload }) =>
        active && payload?.length ? (
          <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-lg">
            <div className="text-[11px] font-medium text-slate-500">
              {isMonth(payload[0].payload.key) ? formatMonth(payload[0].payload.key) : payload[0].payload.key}
            </div>
            <div className="mt-0.5 flex items-center gap-1.5 text-sm font-semibold text-slate-900 tabular-nums">
              <span className="size-2 rounded-full bg-series-1" />
              {formatMetric(y, payload[0].value as number)}
            </div>
          </div>
        ) : null
      }
    />
  )

  return (
    <figure className="overflow-hidden rounded-xl border border-slate-200 bg-white">
      <figcaption className="flex items-center justify-between gap-3 border-b border-slate-100 px-4 py-3">
        <div className="min-w-0">
          <div className="truncate text-sm font-semibold text-slate-900">{title}</div>
          <div className="text-xs text-slate-500">
            {label(y)} by {label(x).toLowerCase()}
          </div>
        </div>
        <div className="flex shrink-0 rounded-lg bg-slate-100 p-0.5">
          {(['chart', 'table'] as const).map((v) => (
            <button
              key={v}
              onClick={() => setView(v)}
              className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition ${
                view === v ? 'bg-white text-slate-900 shadow-sm' : 'text-slate-500 hover:text-slate-700'
              }`}
            >
              {v === 'chart' ? <BarChart3 className="size-3.5" /> : <Table2 className="size-3.5" />}
              {v === 'chart' ? 'Chart' : 'Table'}
            </button>
          ))}
        </div>
      </figcaption>

      {view === 'chart' ? (
        <div className="px-2 pt-4 pb-2" style={{ height: horizontal ? Math.max(240, data.length * 34) : 280 }}>
          <ResponsiveContainer width="100%" height="100%">
            {chartType === 'waterfall' ? (
              <WaterfallBars rows={rows} y={y} />
            ) : chartType === 'line' ? (
              <LineChart data={data} margin={{ top: 4, right: 16, bottom: 0, left: 4 }}>
                <CartesianGrid vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="key" tickFormatter={fmtKey} tick={AXIS} tickLine={false} axisLine={{ stroke: '#e2e8f0' }} minTickGap={16} />
                <YAxis tickFormatter={(v) => formatMetric(y, v, true)} tick={AXIS} tickLine={false} axisLine={false} width={64} domain={['auto', 'auto']} />
                {tooltip}
                <Line
                  type="monotone"
                  dataKey="value"
                  stroke="var(--color-series-1)"
                  strokeWidth={2}
                  dot={data.length <= 14 ? { r: 3, fill: 'var(--color-series-1)', stroke: '#fff', strokeWidth: 2 } : false}
                  activeDot={{ r: 5, stroke: '#fff', strokeWidth: 2 }}
                />
              </LineChart>
            ) : horizontal ? (
              <BarChart data={data} layout="vertical" margin={{ top: 0, right: 24, bottom: 0, left: 8 }} barCategoryGap={6}>
                <CartesianGrid horizontal={false} stroke="#f1f5f9" />
                <XAxis type="number" tickFormatter={(v) => formatMetric(y, v, true)} tick={AXIS} tickLine={false} axisLine={false} />
                <YAxis type="category" dataKey="key" tick={AXIS} tickLine={false} axisLine={false} width={120} />
                {tooltip}
                <Bar dataKey="value" fill="var(--color-series-1)" radius={[0, 4, 4, 0]} maxBarSize={22} />
              </BarChart>
            ) : (
              <BarChart data={data} margin={{ top: 4, right: 16, bottom: 0, left: 4 }} barCategoryGap="28%">
                <CartesianGrid vertical={false} stroke="#f1f5f9" />
                <XAxis dataKey="key" tick={AXIS} tickLine={false} axisLine={{ stroke: '#e2e8f0' }} />
                <YAxis tickFormatter={(v) => formatMetric(y, v, true)} tick={AXIS} tickLine={false} axisLine={false} width={64} />
                {tooltip}
                <Bar dataKey="value" fill="var(--color-series-1)" radius={[4, 4, 0, 0]} maxBarSize={56} />
              </BarChart>
            )}
          </ResponsiveContainer>
        </div>
      ) : (
        <ResultTable columns={[label(x), label(y)]} rows={rows.map(([k, v]) => [isMonth(k) ? formatMonth(k) : k, formatMetric(y, v)])} />
      )}
    </figure>
  )
}

export function ResultTable({ columns, rows, maxHeight = 300 }: { columns: string[]; rows: unknown[][]; maxHeight?: number }) {
  return (
    <div className="overflow-auto" style={{ maxHeight }}>
      <table className="w-full text-left text-[13px]">
        <thead className="sticky top-0 bg-slate-50 text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
          <tr>
            {columns.map((c) => (
              <th key={c} className="border-b border-slate-200 px-4 py-2 whitespace-nowrap">
                {c}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100">
          {rows.map((r, i) => (
            <tr key={i} className="hover:bg-slate-50">
              {r.map((cell, j) => (
                <td key={j} className={`px-4 py-2 whitespace-nowrap text-slate-700 ${typeof cell === 'number' || j > 0 ? 'tabular-nums' : ''}`}>
                  {cell === null || cell === undefined ? <span className="text-slate-300">null</span> : String(cell)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function WaterfallBars({ rows, y }: { rows: Row[]; y: string }) {
  // Totals are much larger than the changes, so show 3 significant decimals (e.g. R$1.004M, not R$1M).
  // Review scores live on a 1-5 scale, so they always get 2 decimals.
  const isScore = formatOf(y) === 'score'
  const compact = new Intl.NumberFormat('en-US', { notation: 'compact', maximumFractionDigits: 3 })
  const money = formatOf(y) === 'currency' ? 'R$' : ''
  const short = (v: number) => (isScore ? v.toFixed(2) : `${money}${compact.format(v)}`)
  const data = toWaterfall(rows).map((d) => ({
    ...d,
    // totals need 3 decimals to be told apart; changes read better rounded (+R$417.6K)
    label: d.kind === 'total' ? short(d.change) : `${d.kind === 'up' ? '+' : '−'}${isScore ? Math.abs(d.change).toFixed(2) : formatMetric(y, Math.abs(d.change), true)}`,
  }))
  const lows = data.map((d) => (d.kind === 'total' ? d.bar : d.base))
  const highs = data.map((d) => d.base + d.bar)
  const span = Math.max(...highs) - Math.min(...lows) || 1
  const domain: [number, number] = [Math.max(0, Math.min(...lows) - span * 0.25), Math.max(...highs) + span * 0.1]
  return (
    <BarChart data={data} margin={{ top: 18, right: 16, bottom: 0, left: 4 }} barCategoryGap="22%">
      <CartesianGrid vertical={false} stroke="#f1f5f9" />
      <XAxis dataKey="key" tick={AXIS} tickLine={false} axisLine={{ stroke: '#e2e8f0' }} interval={0} />
      <YAxis tickFormatter={short} tick={AXIS} tickLine={false} axisLine={false} width={72}
        domain={domain} allowDataOverflow />
      <Tooltip
        cursor={{ fill: '#f1f5f9' }}
        content={({ active, payload }) => {
          if (!active || !payload?.length) return null
          const p = payload[0].payload as WaterfallPoint
          const sign = p.kind === 'up' ? '+' : p.kind === 'down' ? '−' : ''
          return (
            <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 shadow-lg">
              <div className="text-[11px] font-medium text-slate-500">{p.key}</div>
              <div className="mt-0.5 text-sm font-semibold text-slate-900 tabular-nums">
                {sign}{formatMetric(y, Math.abs(p.change))}
              </div>
            </div>
          )
        }}
      />
      <Bar dataKey="base" stackId="w" fill="transparent" isAnimationActive={false} />
      <Bar dataKey="bar" stackId="w" radius={[4, 4, 0, 0]} maxBarSize={56}>
        {data.map((d) => (
          <Cell key={d.key} fill={WATERFALL_COLORS[d.kind]} />
        ))}
        <LabelList dataKey="label" position="top" style={{ fontSize: 11, fill: '#475569' }} />
      </Bar>
    </BarChart>
  )
}
