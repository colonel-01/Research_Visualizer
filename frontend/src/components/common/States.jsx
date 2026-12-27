import { AlertTriangle, BookOpen, RotateCcw } from 'lucide-react'

export function LoadingState({ label = 'Loading...' }) {
  return (
    <div className="flex flex-col items-center justify-center gap-4 rounded-xl border border-slate-200 bg-white px-6 py-12 text-sm text-slate-500">
      <span className="relative flex h-10 w-10 items-center justify-center">
        <span className="absolute inset-0 animate-ping rounded-full bg-indigo-200/60" />
        <span className="absolute h-2.5 w-2.5 -translate-x-3 rounded-full bg-indigo-500" />
        <span className="absolute h-2.5 w-2.5 translate-x-3 rounded-full bg-marker" />
        <span className="absolute h-2.5 w-2.5 -translate-y-3 rounded-full bg-slate-700" />
      </span>
      <span className="font-medium tracking-wide">{label}</span>
    </div>
  )
}

export function EmptyState({ title = 'No results', text = 'Try changing your search or filters.' }) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 bg-white/50 px-6 py-12 text-center">
      <span className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-slate-100 text-slate-500">
        <BookOpen size={20} />
      </span>
      <p className="font-display text-lg font-semibold text-slate-800">{title}</p>
      <p className="mx-auto mt-1 max-w-md text-sm leading-6 text-slate-500">{text}</p>
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="rounded-xl border border-red-200 bg-red-50/80 px-5 py-4 text-sm text-red-800">
      <div className="flex items-start justify-between gap-4">
        <span className="flex items-start gap-2.5">
          <AlertTriangle size={17} className="mt-0.5 shrink-0 text-red-500" />
          <span className="leading-6">
            {typeof error === 'string' ? error : error?.message || 'Something went wrong.'}
          </span>
        </span>
        {onRetry && (
          <button
            type="button"
            onClick={onRetry}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100"
          >
            <RotateCcw size={13} /> Retry
          </button>
        )}
      </div>
    </div>
  )
}
