import { useCallback, useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { getAuthor, getAuthorCollaborators, getAuthorMetrics, listAuthors } from '../api/authors'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Authors() {
  const [params, setParams] = useSearchParams()
  const [query, setQuery] = useState(params.get('q') || '')
  const [authors, setAuthors] = useState([])
  const [selected, setSelected] = useState(null)
  const [collaborators, setCollaborators] = useState([])
  const [metrics, setMetrics] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [detailError, setDetailError] = useState('')
  const initialName = useRef(params.get('q') || '')
  const selectionRef = useRef(null)

  const load = useCallback(
    async (event) => {
      event?.preventDefault()
      setLoading(true)
      setError('')
      const trimmed = query.trim()
      setParams(trimmed ? { q: trimmed } : {})
      try {
        const data = await listAuthors({ limit: 30, name: trimmed || undefined })
        setAuthors(data)
      } catch (err) {
        setError(err)
      } finally {
        setLoading(false)
      }
    },
    [query, setParams],
  )

  useEffect(() => {
    let active = true
    listAuthors({ limit: 30, name: initialName.current || undefined })
      .then((data) => {
        if (active) setAuthors(data)
      })
      .catch((err) => {
        if (active) setError(err)
      })
      .finally(() => {
        if (active) setLoading(false)
      })
    return () => {
      active = false
    }
  }, [])

  const selectAuthor = async (author) => {
    selectionRef.current = author.id
    setSelected(author)
    setMetrics(null)
    setCollaborators([]) // don't show the previous author's collaborators
    setDetailError('')
    try {
      const [detail, coauthors, authorMetrics] = await Promise.all([
        getAuthor(author.id),
        getAuthorCollaborators(author.id, 20),
        getAuthorMetrics(author.id).catch(() => null),
      ])
      if (selectionRef.current !== author.id) return // a newer click won
      setSelected(detail)
      setCollaborators(coauthors)
      setMetrics(authorMetrics)
    } catch (err) {
      if (selectionRef.current === author.id) setDetailError(err)
    }
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Authors</h1>
        <p className="mt-1 text-sm text-slate-500">
          Profiles and collaborations available through the author API.
        </p>
      </div>

      <form onSubmit={load} className="flex gap-2">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search authors"
          className="h-10 flex-1 rounded-lg border border-slate-200 bg-white px-3 text-sm"
        />
        <button
          type="submit"
          className="rounded-lg bg-indigo-600 px-4 text-sm font-semibold text-white"
        >
          Search
        </button>
      </form>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState error={error} onRetry={load} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
          <div className="space-y-2">
            {authors.length ? (
              authors.map((author) => (
                <button
                  key={author.id}
                  type="button"
                  onClick={() => selectAuthor(author)}
                  className={`w-full rounded-lg border p-3 text-left ${
                    selected?.id === author.id
                      ? 'border-indigo-300 bg-indigo-50'
                      : 'border-slate-200 bg-white'
                  }`}
                >
                  <p className="font-semibold">{author.name}</p>
                  <p className="mt-1 text-xs text-slate-500">
                    {author.affiliations?.join(', ') || 'No affiliation data'}
                  </p>
                </button>
              ))
            ) : (
              <EmptyState title="No authors" />
            )}
          </div>

          <aside className="rounded-xl border border-slate-200 bg-white p-5">
            {selected ? (
              <>
                <h2 className="font-display text-xl font-semibold">{selected.name}</h2>
                {detailError && (
                  <div className="mt-3">
                    <ErrorState error={detailError} onRetry={() => selectAuthor(selected)} />
                  </div>
                )}
                {selected.affiliations?.length > 0 && (
                  <p className="mt-2 text-sm text-slate-600">
                    {selected.affiliations.join(', ')}
                  </p>
                )}
                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  {[
                    ['Citations', metrics?.citations],
                    ['h-index', metrics?.h_index ?? selected.h_index],
                    ['i10-index', metrics?.i10_index],
                  ].map(([label, value]) => (
                    <div key={label} className="rounded-lg bg-slate-50 p-3">
                      <p className="text-xs text-slate-400">{label}</p>
                      <p className="mt-1 font-semibold">{value ?? 'Unavailable'}</p>
                    </div>
                  ))}
                  <div className="rounded-lg bg-slate-50 p-3">
                    <p className="text-xs text-slate-400">Paper count</p>
                    <p className="mt-1 font-semibold">{selected.paper_count ?? 'Unavailable'}</p>
                  </div>
                </div>
                {metrics && (
                  <p className="mt-2 text-xs text-slate-500">
                    {metrics.source === 'google_scholar' ? (
                      <>
                        Metrics from{' '}
                        <Link
                          to={`/scholar/${metrics.scholar_id}`}
                          className="font-medium text-indigo-700 hover:underline"
                        >
                          Google Scholar profile
                        </Link>
                      </>
                    ) : (
                      `Calculated only from the ${metrics.papers} ${metrics.papers === 1 ? 'paper' : 'papers'} by this author in your collection.`
                    )}
                  </p>
                )}
                {collaborators.length > 0 && (
                  <div className="mt-5">
                    <h3 className="text-sm font-semibold">Collaborators</h3>
                    <div className="mt-2 flex flex-wrap gap-2">
                      {collaborators.map((item) => (
                        <span
                          key={item.id}
                          className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-600"
                        >
                          {item.name}
                        </span>
                      ))}
                    </div>
                  </div>
                )}
              </>
            ) : (
              <EmptyState
                title="Select an author"
                text="Choose an author profile to see available details."
              />
            )}
          </aside>
        </div>
      )}
    </div>
  )
}
