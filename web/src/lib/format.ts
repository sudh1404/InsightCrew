const CURRENCY = new Set(['mrr', 'arr', 'arpa', 'revenue_collected'])
const PERCENT = new Set(['customer_churn_rate', 'failed_payment_rate'])

const LABELS: Record<string, string> = {
  mrr: 'MRR',
  arr: 'ARR',
  arpa: 'ARPA',
  active_customers: 'Active customers',
  new_customers: 'New customers',
  churned_customers: 'Churned customers',
  customer_churn_rate: 'Churn rate',
  revenue_collected: 'Revenue collected',
  failed_payment_rate: 'Failed payment rate',
  support_tickets: 'Support tickets',
  avg_csat: 'Avg. CSAT',
  avg_resolution_hours: 'Avg. resolution hours',
  plan: 'Plan',
  country: 'Country',
  industry: 'Industry',
  acquisition_channel: 'Acquisition channel',
  month: 'Month',
}

export const label = (key: string) =>
  LABELS[key] ?? key.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

export type Format = 'currency' | 'number' | 'percent'

export const formatOf = (metric: string): Format =>
  CURRENCY.has(metric) ? 'currency' : PERCENT.has(metric) ? 'percent' : 'number'

export function formatValue(value: number | null | undefined, format: Format, compact = false): string {
  if (value === null || value === undefined) return '—'
  if (format === 'percent') return `${value.toFixed(2)}%`
  const opts: Intl.NumberFormatOptions = compact
    ? { notation: 'compact', maximumFractionDigits: 1 }
    : { maximumFractionDigits: format === 'currency' ? 0 : 2 }
  const n = new Intl.NumberFormat('en-US', opts).format(value)
  return format === 'currency' ? `$${n}` : n
}

export const formatMetric = (metric: string, value: number | null | undefined, compact = false) =>
  formatValue(value, formatOf(metric), compact)

export function formatMonth(month: string, short = false): string {
  const [y, m] = month.split('-').map(Number)
  if (!y || !m) return month
  return new Date(y, m - 1).toLocaleDateString('en-US', { month: 'short', year: short ? '2-digit' : 'numeric' })
}

export const isMonth = (s: string) => /^\d{4}-\d{2}$/.test(s)
