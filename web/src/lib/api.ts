import type { ChatResult, Overview, Role } from './types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json() as Promise<T>
}

export const getOverview = () => request<Overview>('/api/overview')

export const sendQuestion = (thread_id: string, question: string, role: Role) =>
  request<ChatResult>('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ thread_id, question, role }),
  })
