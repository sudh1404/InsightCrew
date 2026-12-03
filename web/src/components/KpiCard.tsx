import { ArrowDownRight, ArrowUpRight, Info, Minus } from 'lucide-react'
import { Area, AreaChart, ResponsiveContainer, Tooltip, YAxis } from 'recharts'
import { formatMonth, formatValue } from '../lib/format'
import type { Kpi } from '../lib/types'

// For these metrics a rise is bad news.
const LOWER_IS_BETTER = new Set([
  'late_delivery_rate', 'cancellation_rate', 'low_review_rate', 'avg_delivery_days', 'freight_share',
])

export function KpiCard({ kpi, previousMonth }: { kpi: Kpi; previousMonth: string }) {
  const { value, previous } = kpi
  const change = value !== null && previous ? ((value - previous) / previous) * 100 : null
  const pointChange =
    (kpi.format === 'percent' || kpi.format === 'score') && value !== null && previous !== null ? value - previous : null
  const up = (change ?? 0) > 0
  const flat = change === null || Math.abs(change) < 0.05
  const good = flat ? null : LOWER_IS_BETTER.has(kpi.key) ? !up : up
  const Icon = flat ? Minus : up ? ArrowUpRight : ArrowDownRight
  const gradientId = `spark-${kpi.key}`

  return (
    <div className="group relative flex flex-col justify-between rounded-xl border border-slate-200 bg-white p-4 shadow-[0_1px_2px_rgba(15,23,42,0.04)] transition hover:border-slate-300 hover:shadow-sm">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[13px] font-medium text-slate-500">
          {kpi.label}
          <span title={kpi.definition} className="cursor-help text-slate-300 hover:text-slate-500">
            <Info className="size-3.5" />
          </span>
        </div>
        {!flat && (
          <span
            className={`inline-flex items-center gap-0.5 rounded-full px-1.5 py-0.5 text-[11px] font-semibold ${
              good ? 'bg-emerald-50 text-emerald-700' : 'bg-rose-50 text-rose-700'
            }`}
            title={`vs ${formatMonth(previousMonth)}`}
          >
            <Icon className="size-3" />
            {pointChange !== null
              ? `${Math.abs(pointChange).toFixed(2)}${kpi.format === 'percent' ? ' pts' : ''}`
              : `${Math.abs(change!).toFixed(1)}%`}
          </span>
        )}
      </div>

      <div className="mt-1.5 text-[26px] leading-tight font-semibold tracking-tight text-slate-900 tabular-nums">
        {formatValue(value, kpi.format)}
      </div>
      <div className="mt-2 flex items-end justify-between gap-3">
        <div className="text-[11px] whitespace-nowrap text-slate-400">
          {formatMonth(previousMonth)}: <span className="tabular-nums">{formatValue(previous, kpi.format)}</span>
        </div>
        <div className="h-8 w-24 shrink-0" title="Last 12 months">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={kpi.trend} margin={{ top: 2, right: 2, bottom: 2, left: 2 }}>
              <defs>
                <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="var(--color-series-1)" stopOpacity={0.18} />
                  <stop offset="100%" stopColor="var(--color-series-1)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <YAxis hide domain={['dataMin', 'dataMax']} />
              <Tooltip
                cursor={{ stroke: '#cbd5e1', strokeWidth: 1 }}
                wrapperStyle={{ zIndex: 20 }}
                content={({ active, payload }) =>
                  active && payload?.length ? (
                    <div className="rounded-md bg-slate-900 px-2 py-1 text-[11px] whitespace-nowrap text-white shadow-lg">
                      {formatMonth(payload[0].payload.month)} ·{' '}
                      <span className="font-semibold">{formatValue(payload[0].value as number, kpi.format)}</span>
                    </div>
                  ) : null
                }
              />
              <Area
                type="monotone"
                dataKey="value"
                stroke="var(--color-series-1)"
                strokeWidth={2}
                fill={`url(#${gradientId})`}
                dot={false}
                activeDot={{ r: 3, strokeWidth: 2, stroke: '#fff' }}
                isAnimationActive={false}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>
    </div>
  )
}

export function KpiSkeleton() {
  return (
    <div className="h-[106px] animate-pulse rounded-xl border border-slate-200 bg-white p-4">
      <div className="h-3 w-20 rounded bg-slate-100" />
      <div className="mt-4 h-6 w-28 rounded bg-slate-100" />
      <div className="mt-2 h-2.5 w-24 rounded bg-slate-100" />
    </div>
  )
}
