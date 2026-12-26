import { ArrowUpRight, ExternalLink, Quote } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function PaperCard({ paper, actions, score }) {
  const id = paper.id || paper.paper_id
  return (
    <article className="group relative flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white p-5 transition duration-200 hover:-translate-y-0.5 hover:border-indigo-200 hover:shadow-[0_12px_32px_-12px_rgb(27_110_101/0.25)]">
      <span
        aria-hidden="true"
        className="absolute inset-y-0 left-0 w-[3px] bg-gradient-to-b from-indigo-400 to-marker opacity-0 transition-opacity group-hover:opacity-100"
      />
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="mb-1.5 flex flex-wrap items-center gap-x-2.5 gap-y-1 text-[11px] font-semibold uppercase tracking-[0.12em] text-slate-400">
            {paper.year && <span className="text-indigo-700">{paper.year}</span>}
            {paper.venue && <span className="truncate normal-case tracking-normal">{paper.venue}</span>}
          </div>
          <Link
            to={`/papers/${id}`}
            className="font-display text-[1.07rem] font-semibold leading-snug text-slate-900 decoration-marker decoration-2 underline-offset-4 hover:underline"
          >
            {paper.title}
          </Link>
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
            {paper.citation_count != null && (
              <span className="inline-flex items-center gap-1">
                <Quote size={12} /> {paper.citation_count} citations
              </span>
            )}
            {score != null && (
              <span className="inline-flex items-center gap-1.5">
                <span className="relative h-1.5 w-12 overflow-hidden rounded-full bg-slate-100">
                  <span
                    className="absolute inset-y-0 left-0 rounded-full bg-indigo-500"
                    style={{ width: `${Math.max(4, Math.min(100, Number(score) * 100))}%` }}
                  />
                </span>
                Relevance: {Number(score).toFixed(3)}
              </span>
            )}
          </div>
        </div>
        {actions}
      </div>
      {paper.abstract && (
        <p className="mt-3 line-clamp-3 text-sm leading-6 text-slate-600">{paper.abstract}</p>
      )}
      {paper.topics?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-1.5">
          {paper.topics.slice(0, 5).map((topic) => (
            <span
              key={topic}
              className="rounded-md border border-indigo-100 bg-indigo-50/70 px-2 py-0.5 text-[11.5px] font-medium text-indigo-800"
            >
              {topic}
            </span>
          ))}
        </div>
      )}
      <div className="mt-auto flex items-center gap-4 pt-4 text-xs">
        <div className="flex w-full items-center gap-4 border-t border-slate-100 pt-3">
          {paper.doi && (
            <a
              href={`https://doi.org/${paper.doi}`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-slate-500 hover:text-indigo-700"
            >
              DOI <ExternalLink size={12} />
            </a>
          )}
          {paper.url && (
            <a
              href={paper.url}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 font-medium text-slate-500 hover:text-indigo-700"
            >
              Source <ExternalLink size={12} />
            </a>
          )}
          <Link
            to={`/papers/${id}`}
            className="ml-auto inline-flex items-center gap-1 rounded-full bg-slate-100 px-3 py-1 font-semibold text-slate-800 transition group-hover:bg-indigo-600 group-hover:text-white"
          >
            View paper <ArrowUpRight size={13} />
          </Link>
        </div>
      </div>
    </article>
  )
}
