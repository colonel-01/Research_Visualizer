import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { Bookmark, BookmarkCheck, GitBranch, Quote } from 'lucide-react'
import { getPaper, getSimilarPapers } from '../api/papers'
import { addBookmark, checkBookmark, removeBookmark } from '../api/bookmarks'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function PaperDetails() {
  const { paperId } = useParams()
  const { userId } = useUser()
  const [paper, setPaper] = useState(null)
  const [similar, setSimilar] = useState([])
  const [bookmarked, setBookmarked] = useState(false)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([
      getPaper(paperId),
      getSimilarPapers(paperId, 6),
      userId ? checkBookmark(userId, paperId).then((r) => r.is_bookmarked).catch(() => false) : Promise.resolve(false),
    ]).then(([paperData, similarData, bookmarkData]) => {
      if (!active) return
      setPaper(paperData); setSimilar(similarData); setBookmarked(bookmarkData)
    }).catch((err) => active && setError(err)).finally(() => active && setLoading(false))
    return () => { active = false }
  }, [paperId, userId])

  const toggleBookmark = async () => {
    if (!userId) return
    try {
      if (bookmarked) await removeBookmark(userId, paperId)
      else await addBookmark({ user_id: userId, paper_id: paperId, tags: [] })
      setBookmarked(!bookmarked)
    } catch (err) { setError(err) }
  }

  if (loading) return <LoadingState label="Loading paper details..." />
  if (error) return <ErrorState error={error} />
  if (!paper) return <EmptyState title="Paper not found" />

  return (
    <div className="space-y-7">
      <article className="rounded-xl border border-slate-200 bg-white p-6">
        <div className="flex items-start justify-between gap-4">
          <div>
            <p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Research paper</p>
            <h1 className="mt-2 max-w-4xl text-2xl font-bold leading-tight text-slate-950">{paper.title}</h1>
          </div>
          <div className="flex shrink-0 gap-2">
            <Link to={`/graph?paperId=${paperId}`} className="rounded-lg border border-slate-200 p-2.5 text-slate-600 hover:text-indigo-700" title="Explore in graph"><GitBranch size={18} /></Link>
            {userId && <button type="button" onClick={toggleBookmark} className={`rounded-lg border p-2.5 ${bookmarked ? 'border-indigo-200 bg-indigo-50 text-indigo-700' : 'border-slate-200 text-slate-600'}`} title={bookmarked ? 'Remove bookmark' : 'Add bookmark'}>{bookmarked ? <BookmarkCheck size={18} /> : <Bookmark size={18} />}</button>}
          </div>
        </div>
        <div className="mt-4 flex flex-wrap gap-3 text-sm text-slate-500">
          {paper.year && <span>{paper.year}</span>}
          {paper.venue && <span>{paper.venue}</span>}
          {paper.citation_count != null && <span className="inline-flex items-center gap-1"><Quote size={14} /> {paper.citation_count} citations</span>}
        </div>
        {paper.abstract && <p className="mt-5 leading-7 text-slate-700">{paper.abstract}</p>}
        <dl className="mt-6 grid gap-4 border-t border-slate-100 pt-5 sm:grid-cols-2 lg:grid-cols-3">
          {paper.doi && <div><dt className="text-xs text-slate-400">DOI</dt><dd className="mt-1 text-sm">{paper.doi}</dd></div>}
          {paper.arxiv_id && <div><dt className="text-xs text-slate-400">arXiv ID</dt><dd className="mt-1 text-sm">{paper.arxiv_id}</dd></div>}
          {paper.methodology && <div><dt className="text-xs text-slate-400">Methodology</dt><dd className="mt-1 text-sm">{paper.methodology}</dd></div>}
        </dl>
      </article>
      {similar.length > 0 && <section><h2 className="mb-3 text-lg font-semibold">Related papers</h2><div className="grid gap-4 lg:grid-cols-2">{similar.map((item) => <PaperCard key={item.id || item.paper_id} paper={item} score={item.score} />)}</div></section>}
    </div>
  )
}
