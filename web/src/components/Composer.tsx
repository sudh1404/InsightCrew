import { ArrowUp } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'

export function Composer({ onSend, busy }: { onSend: (q: string) => void; busy: boolean }) {
  const [value, setValue] = useState('')
  const ref = useRef<HTMLTextAreaElement>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [value])

  const submit = () => {
    const q = value.trim()
    if (!q || busy) return
    onSend(q)
    setValue('')
  }

  return (
    <form
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
      className="flex items-end gap-2 rounded-2xl border border-slate-200 bg-white p-2 pl-4 shadow-[0_4px_24px_-8px_rgba(15,23,42,0.12)] transition focus-within:border-blue-400 focus-within:ring-4 focus-within:ring-blue-100"
    >
      <textarea
        ref={ref}
        rows={1}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
            e.preventDefault()
            submit()
          }
        }}
        placeholder="Ask a question about your business data…"
        className="max-h-40 flex-1 resize-none bg-transparent py-2 text-[15px] text-slate-900 outline-none placeholder:text-slate-400"
        autoFocus
      />
      <button
        type="submit"
        disabled={!value.trim() || busy}
        className="flex size-9 shrink-0 items-center justify-center rounded-xl bg-blue-600 text-white shadow-sm transition hover:bg-blue-700 disabled:bg-slate-200 disabled:text-slate-400"
        aria-label="Send"
      >
        <ArrowUp className="size-4" />
      </button>
    </form>
  )
}
