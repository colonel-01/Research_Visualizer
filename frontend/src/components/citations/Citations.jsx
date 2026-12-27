import { ArrowDown, ArrowUp, Check, CircleHelp } from 'lucide-react'

const STATUSES = {
  consistent: {
    label: 'Confirmed',
    help: 'OpenAlex or Crossref report a similar count.',
    icon: Check,
    className: 'bg-emerald-50 text-emerald-800',
  },
  higher: {
    label: 'Higher here',
    help: 'This count is above the other databases. Google Scholar also counts theses, preprints and reports.',
    icon: ArrowUp,
    className: 'bg-amber-50 text-amber-800',
  },
  lower: {
    label: 'Lower here',
    help: 'Another database found more citations than this count.',
    icon: ArrowDown,
    className: 'bg-amber-50 text-amber-800',
  },
  not_found: {
    label: 'Not found',
    help: 'OpenAlex and Crossref do not list this paper, so its count cannot be checked.',
    icon: CircleHelp,
    className: 'bg-slate-100 text-slate-600',
  },
}

export function CitationStatus({ status }) {
  const item = STATUSES[status]
  if (!item) return <span className="text-xs text-slate-400">Not checked</span>
  const Icon = item.icon
  return (
    <span
      title={item.help}
      className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${item.className}`}
    >
      <Icon size={12} aria-hidden="true" /> {item.label}
    </span>
  )
}

export function CitingPapers({ data }) {
  if (!data?.results?.length) {
    return <p className="text-sm text-slate-500">OpenAlex lists no papers citing this one.</p>
  }
  return (
    <div>
      <p className="text-sm text-slate-600">
        OpenAlex lists {data.total} citing {data.total === 1 ? 'paper' : 'papers'}
        {data.total > data.shown ? `, newest ${data.shown} shown` : ''}.{' '}
        {data.self_citations
          ? `${data.self_citations} of those shown ${data.self_citations === 1 ? 'is a self-citation' : 'are self-citations'}.`
          : 'None of those shown are self-citations.'}
      </p>
      <ul className="mt-3 max-h-80 space-y-3 overflow-y-auto pr-2">
        {data.results.map((item) => (
          <li key={item.openalex_id} className="text-sm">
            <a
              href={item.url}
              target="_blank"
              rel="noreferrer"
              className="font-medium text-slate-900 hover:text-indigo-700 hover:underline"
            >
              {item.title}
            </a>
            {item.is_self_citation && (
              <span className="ml-2 rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">
                Self-citation
              </span>
            )}
            <p className="mt-0.5 text-xs text-slate-500">
              {[item.authors.join(', '), item.venue, item.year].filter(Boolean).join(', ')}
            </p>
          </li>
        ))}
      </ul>
    </div>
  )
}
