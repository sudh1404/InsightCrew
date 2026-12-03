const CURRENCY = new Set(['revenue', 'avg_order_value', 'revenue_change'])
const PERCENT = new Set([
  'repeat_customer_rate', 'cancellation_rate', 'late_delivery_rate', 'low_review_rate', 'freight_share',
])
const POINTS = new Set(['late_delivery_rate_change'])
const SCORE = new Set(['avg_review_score'])

const LABELS: Record<string, string> = {
  revenue: 'Revenue',
  orders: 'Orders',
  avg_order_value: 'Avg. order value',
  customers: 'Customers',
  new_customers: 'New customers',
  repeat_customer_rate: 'Repeat customer rate',
  cancellation_rate: 'Cancellation rate',
  late_delivery_rate: 'Late delivery rate',
  avg_delivery_days: 'Avg. delivery days',
  avg_review_score: 'Avg. review score',
  low_review_rate: 'Low review rate',
  freight_share: 'Freight share',
  active_sellers: 'Active sellers',
  revenue_change: 'Revenue change',
  late_delivery_rate_change: 'Late delivery rate change',
  category: 'Category',
  customer_state: 'Customer state',
  seller_state: 'Seller state',
  payment_type: 'Payment type',
  driver: 'Driver',
  step: 'Step',
  month: 'Month',
}

export const label = (key: string): string =>
  LABELS[key] ?? key.replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase())

export type Format = 'currency' | 'number' | 'percent' | 'points' | 'score'

export const formatOf = (metric: string): Format =>
  CURRENCY.has(metric) ? 'currency'
    : PERCENT.has(metric) ? 'percent'
    : POINTS.has(metric) ? 'points'
    : SCORE.has(metric) ? 'score'
    : 'number'

export function formatValue(value: number | null | undefined, format: Format, compact = false): string {
  if (value === null || value === undefined) return '—'
  if (format === 'percent') return `${value.toFixed(2)}%`
  if (format === 'points') return `${value.toFixed(2)} pts`
  if (format === 'score') return value.toFixed(2)
  const opts: Intl.NumberFormatOptions = compact
    ? { notation: 'compact', maximumFractionDigits: 1 }
    : { maximumFractionDigits: format === 'currency' ? 0 : 2 }
  const n = new Intl.NumberFormat('en-US', opts).format(value)
  return format === 'currency' ? `R$${n}` : n
}

export const formatMetric = (metric: string, value: number | null | undefined, compact = false) =>
  formatValue(value, formatOf(metric), compact)

export function formatMonth(month: string, short = false): string {
  const [y, m] = month.split('-').map(Number)
  if (!y || !m) return month
  return new Date(y, m - 1).toLocaleDateString('en-US', { month: 'short', year: short ? '2-digit' : 'numeric' })
}

export const isMonth = (s: string) => /^\d{4}-\d{2}$/.test(s)
