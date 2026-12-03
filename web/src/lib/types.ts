export type Role = 'analyst' | 'viewer'

export interface Kpi {
  key: string
  label: string
  format: 'currency' | 'number' | 'percent' | 'points' | 'score'
  value: number | null
  previous: number | null
  definition: string
  trend: { month: string; value: number | null }[]
}

export interface Overview {
  company: string
  first_month: string
  latest_month: string
  previous_month: string
  kpis: Kpi[]
  examples: string[]
  model: string
  fallback_model: string | null
}

export type Row = [string, number | null]

export type Artifact =
  | { kind: 'metric'; agent: string; metric: string; month: string; value: number | null; definition: string }
  | { kind: 'trend'; agent: string; metric: string; rows: Row[]; definition: string }
  | { kind: 'breakdown'; agent: string; metric: string; dimension: string; month: string; rows: Row[]; definition: string }
  | { kind: 'chart'; agent: string; chart_type: 'line' | 'bar' | 'waterfall'; title: string; x: string; y: string; rows: Row[]; definition: string }
  | { kind: 'sql'; agent: string; query: string; row_count: number; truncated: boolean; columns: string[]; rows: unknown[][] }
  | { kind: 'blocked'; agent: string; reason: string; query?: string }

export interface ChatResult {
  answer: string
  agents: string[]
  artifacts: Artifact[]
  error: string | null
}

export type Message =
  | { id: string; role: 'user'; content: string }
  | {
      id: string
      role: 'assistant'
      content: string
      agents: string[]
      artifacts: Artifact[]
      error: string | null
      elapsed: number
    }
