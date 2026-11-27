import { Bookmark, ExternalLink, Quote } from 'lucide-react'
import { Link } from 'react-router-dom'

export default function PaperCard({ paper, actions, score }) {
  const id = paper.id || paper.paper_id
  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm transition hover:border-indigo-200 hover:shadow-md">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <Link to={`/papers/${id}`} className="text-base font-semibold leading-snug text-slate-900 hover:text-indigo-700">
            {paper.title}
          </Link>
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
            {paper.year && <span>{paper.year}</span>}
            {paper.venue && <span>{paper.venue}</span>}
            {paper.citation_count != null && (
              <span className="inline-flex items-center gap-1"><Quote size={12} /> {paper.citation_count} citations</span>
            )}
            {score != null && <span>Relevance: {Number(score).toFixed(3)}</span>}
          </div>
        </div>
        {actions}
      </div>
      {paper.abstract && (
        <p className="mt-3 line-clamp-3 text-sm leading-6 text-slate-600">{paper.abstract}</p>
      )}
      {paper.topics?.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {paper.topics.slice(0, 5).map((topic) => (
            <span key={topic} className="rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-medium text-indigo-700">
              {topic}
            </span>
          ))}
        </div>
      )}
      <div className="mt-4 flex items-center gap-4 border-t border-slate-100 pt-3 text-xs">
        {paper.doi && (
          <a href={`https://doi.org/${paper.doi}`} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-indigo-700">
            DOI <ExternalLink size={12} />
          </a>
        )}
        {paper.url && (
          <a href={paper.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-slate-600 hover:text-indigo-700">
            Source <ExternalLink size={12} />
          </a>
        )}
        <Link to={`/papers/${id}`} className="ml-auto inline-flex items-center gap-1 font-semibold text-indigo-700">
          <Bookmark size={13} /> View paper
        </Link>
      </div>
    </article>
  )
}
