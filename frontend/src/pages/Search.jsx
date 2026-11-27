import { useCallback, useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ExternalLink, Search as SearchIcon } from 'lucide-react'
import { hybridSearch, semanticSearch, textSearch } from '../api/search'
import { ingestArxiv, ingestOpenAlex, searchArxiv, searchOpenAlex } from '../api/discovery'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

const PAGE_SIZE = 20

function ProviderPaperCard({ paper, source, status, onIngest }) {
  const authors = (paper.authors || []).map((author) => author.name).filter(Boolean)

  return (
    <article className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="text-base font-semibold leading-snug text-slate-900">{paper.title || 'Untitled paper'}</h2>
          <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-xs text-slate-500">
            {paper.year && <span>{paper.year}</span>}
            {paper.venue && <span>{paper.venue}</span>}
            <span>{source === 'openalex' ? 'OpenAlex' : 'arXiv'}</span>
            {paper.is_open_access && <span>Open access</span>}
          </div>
          {authors.length > 0 && <p className="mt-2 text-xs text-slate-500">{authors.join(', ')}</p>}
        </div>
        <button
          type="button"
          onClick={() => onIngest(paper)}
          disabled={status?.loading || status?.success}
          className="shrink-0 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {status?.loading ? 'Ingesting...' : status?.success ? 'Added' : 'Ingest'}
        </button>
      </div>
      {paper.abstract && <p className="mt-3 line-clamp-4 text-sm leading-6 text-slate-600">{paper.abstract}</p>}
      <div className="mt-4 flex items-center gap-4 border-t border-slate-100 pt-3 text-xs">
        {paper.doi && (
          <a href={`https://doi.org/${paper.doi}`} target="_blank" rel="noreferrer" className="font-medium text-slate-600 hover:text-indigo-700">
            DOI <ExternalLink className="inline" size={12} />
          </a>
        )}
        {paper.url && (
          <a href={paper.url} target="_blank" rel="noreferrer" className="font-medium text-slate-600 hover:text-indigo-700">
            Provider page <ExternalLink className="inline" size={12} />
          </a>
        )}
      </div>
      {status?.message && <p role="status" className="mt-3 text-sm text-green-700">{status.message}</p>}
      {status?.error && <p role="alert" className="mt-3 text-sm text-red-700">{status.error}</p>}
    </article>
  )
}

export default function Search() {
  const [params, setParams] = useSearchParams()
  const [query, setQuery] = useState(params.get('q') || '')
  const initialSource = params.get('source')
  const [source, setSource] = useState(
    ['openalex', 'arxiv'].includes(initialSource) ? initialSource : 'collection',
  )
  const [mode, setMode] = useState('semantic')
  const [year, setYear] = useState('')
  const [topic, setTopic] = useState(params.get('topic') || '')
  const [results, setResults] = useState([])
  const [resultCount, setResultCount] = useState(0)
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(Boolean(params.get('q')))
  const [error, setError] = useState('')
  const [ingestStatuses, setIngestStatuses] = useState({})
  const initialSearchStarted = useRef(false)

  const runSearch = useCallback(async (event, requestedPage = 1) => {
    event?.preventDefault()
    const searchTerm = query.trim()
    if (!searchTerm) {
      setError('Enter a search term to find papers.')
      return
    }

    setLoading(true)
    setError('')
    setResults([])
    setResultCount(0)
    setPage(requestedPage)
    setIngestStatuses({})
    setParams({
      q: searchTerm,
      ...(source !== 'collection' ? { source } : {}),
      ...(source === 'collection' && topic ? { topic } : {}),
    })

    try {
      let data
      if (source === 'openalex') {
        data = await searchOpenAlex(searchTerm, requestedPage, PAGE_SIZE)
        setResults(data.results)
        setResultCount(data.count)
      } else if (source === 'arxiv') {
        data = await searchArxiv(searchTerm, (requestedPage - 1) * PAGE_SIZE, PAGE_SIZE)
        setResults(data.results)
        setResultCount(data.count)
      } else {
        if (mode === 'text') data = await textSearch(searchTerm, PAGE_SIZE)
        else if (mode === 'hybrid') data = await hybridSearch(searchTerm, PAGE_SIZE)
        else {
          data = await semanticSearch({
            q: searchTerm,
            limit: PAGE_SIZE,
            year_gte: year || undefined,
            topic: topic || undefined,
          })
        }
        setResults(data)
        setResultCount(data.length)
      }
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }, [mode, query, source, topic, year, setParams])

  useEffect(() => {
    if (initialSearchStarted.current) return
    initialSearchStarted.current = true
    if (query.trim()) void runSearch()
  }, [query, runSearch])

  const ingestPaper = async (paper) => {
    const identifier = source === 'openalex'
      ? paper.provider_id?.split('/').pop()
      : paper.arxiv_id
    const key = paper.provider_id || paper.arxiv_id || paper.title
    if (!identifier) {
      setIngestStatuses((current) => ({
        ...current,
        [key]: { error: 'This provider result is missing its paper identifier.' },
      }))
      return
    }

    setIngestStatuses((current) => ({ ...current, [key]: { loading: true } }))
    try {
      if (source === 'openalex') await ingestOpenAlex(identifier)
      else await ingestArxiv(identifier)
      setIngestStatuses((current) => ({
        ...current,
        [key]: { success: true, message: 'Paper added to ResearchGraph.' },
      }))
    } catch (err) {
      setIngestStatuses((current) => ({
        ...current,
        [key]: { error: err?.message || 'Paper ingestion failed.' },
      }))
    }
  }

  const canGoNext = source !== 'collection'
    && results.length === PAGE_SIZE
    && page * PAGE_SIZE < resultCount

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Discover papers</h1>
        <p className="mt-1 text-sm text-slate-500">Search your collection or discover live results from OpenAlex and arXiv.</p>
      </div>
      <form onSubmit={runSearch} className="rounded-xl border border-slate-200 bg-white p-4">
        <div className="flex flex-col gap-3 lg:flex-row">
          <div className="relative flex-1">
            <SearchIcon className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" size={18} />
            <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search research..." required className="h-11 w-full rounded-lg border border-slate-200 pl-10 pr-3 outline-none focus:border-indigo-400" />
          </div>
          <select
            value={source}
            onChange={(event) => {
              setSource(event.target.value)
              setResults([])
              setError('')
              setPage(1)
            }}
            aria-label="Search source"
            className="h-11 rounded-lg border border-slate-200 bg-white px-3 text-sm"
          >
            <option value="collection">My collection</option>
            <option value="openalex">OpenAlex</option>
            <option value="arxiv">arXiv (AI/ML)</option>
          </select>
          {source === 'collection' && <>
            <select value={mode} onChange={(e) => setMode(e.target.value)} aria-label="Collection search mode" className="h-11 rounded-lg border border-slate-200 bg-white px-3 text-sm">
              <option value="semantic">Semantic</option><option value="hybrid">Hybrid</option><option value="text">Text</option>
            </select>
            {mode === 'semantic' && <>
              <input type="number" value={year} onChange={(e) => setYear(e.target.value)} placeholder="Year >= " className="h-11 w-28 rounded-lg border border-slate-200 px-3 text-sm" />
              <input value={topic} onChange={(e) => setTopic(e.target.value)} placeholder="Topic" className="h-11 w-36 rounded-lg border border-slate-200 px-3 text-sm" />
            </>}
          </>}
          <button type="submit" className="h-11 rounded-lg bg-indigo-600 px-5 text-sm font-semibold text-white hover:bg-indigo-700">Search</button>
        </div>
      </form>
      {source !== 'collection' && (
        <p className="text-xs text-slate-500">
          Provider search does not require MongoDB. Papers are saved only when you click Ingest; PDF retrieval is off by default.
        </p>
      )}
      {loading ? <LoadingState label={`Searching ${source === 'collection' ? 'your collection' : source === 'openalex' ? 'OpenAlex' : 'arXiv'}...`} /> : error ? <ErrorState error={error} onRetry={runSearch} /> : results.length ? (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            {source === 'collection'
              ? results.map((paper) => <PaperCard key={paper.id || paper.paper_id} paper={paper} score={paper.score} />)
              : results.map((paper) => {
                const key = paper.provider_id || paper.arxiv_id || paper.title
                return (
                  <ProviderPaperCard
                    key={key}
                    paper={paper}
                    source={source}
                    status={ingestStatuses[key]}
                    onIngest={ingestPaper}
                  />
                )
              })}
          </div>
          {source !== 'collection' && (
            <div className="flex items-center justify-between">
              <span className="text-sm text-slate-500">{resultCount.toLocaleString()} provider results</span>
              <div className="flex gap-2">
                <button type="button" disabled={page <= 1} onClick={() => runSearch(undefined, page - 1)} className="rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:opacity-50">Previous</button>
                <button type="button" disabled={!canGoNext} onClick={() => runSearch(undefined, page + 1)} className="rounded-lg border border-slate-200 px-3 py-2 text-sm disabled:opacity-50">Next</button>
              </div>
            </div>
          )}
        </>
      ) : <EmptyState title="No search results" text={source === 'collection' ? 'Enter a query and choose a supported search mode.' : 'Try another topic or search phrase.'} />}
    </div>
  )
}
