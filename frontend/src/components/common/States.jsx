export function LoadingState({ label = 'Loading...' }) {
  return (
    <div className="flex items-center justify-center gap-3 rounded-xl border border-slate-200 bg-white px-6 py-10 text-sm text-slate-500">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-indigo-200 border-t-indigo-600" />
      {label}
    </div>
  )
}

export function EmptyState({ title = 'No results', text = 'Try changing your search or filters.' }) {
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center">
      <p className="font-semibold text-slate-700">{title}</p>
      <p className="mt-1 text-sm text-slate-500">{text}</p>
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-700">
      <div className="flex items-center justify-between gap-4">
        <span>{typeof error === 'string' ? error : error?.message || 'Something went wrong.'}</span>
        {onRetry && (
          <button type="button" onClick={onRetry} className="font-semibold text-red-800 hover:underline">
            Retry
          </button>
        )}
      </div>
    </div>
  )
}
