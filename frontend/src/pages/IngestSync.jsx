import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { createPaper, getHealth, getSyncStats, triggerBatchSync } from '../api/papers'
import { ErrorState, LoadingState } from '../components/common/States'

export default function IngestSync() {
  const [title, setTitle] = useState('')
  const [abstract, setAbstract] = useState('')
  const [year, setYear] = useState('')
  const [venue, setVenue] = useState('')
  const [doi, setDoi] = useState('')
  const [arxivId, setArxivId] = useState('')
  const [topics, setTopics] = useState('')
  const [methodology, setMethodology] = useState('')
  const [datasets, setDatasets] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [ingestResult, setIngestResult] = useState(null)
  const [ingestError, setIngestError] = useState('')

  const [health, setHealth] = useState(null)
  const [stats, setStats] = useState(null)
  const [syncLoading, setSyncLoading] = useState(true)
  const [syncMessage, setSyncMessage] = useState('')
  const [syncError, setSyncError] = useState('')

  const loadStatus = useCallback(async () => {
    setSyncLoading(true)
    setSyncError('')
    const [healthRes, statsRes] = await Promise.allSettled([getHealth(), getSyncStats()])
    if (healthRes.status === 'fulfilled') setHealth(healthRes.value)
    if (statsRes.status === 'fulfilled') setStats(statsRes.value)
    if (healthRes.status === 'rejected' && statsRes.status === 'rejected') {
      setSyncError(healthRes.reason || statsRes.reason)
    }
    setSyncLoading(false)
  }, [])

  useEffect(() => {
    let active = true
    Promise.allSettled([getHealth(), getSyncStats()]).then(([healthRes, statsRes]) => {
      if (!active) return
      if (healthRes.status === 'fulfilled') setHealth(healthRes.value)
      if (statsRes.status === 'fulfilled') setStats(statsRes.value)
      if (healthRes.status === 'rejected' && statsRes.status === 'rejected') {
        setSyncError(healthRes.reason || statsRes.reason)
      }
      setSyncLoading(false)
    })
    return () => {
      active = false
    }
  }, [])

  const submitPaper = async (event) => {
    event.preventDefault()
    if (!title.trim()) return
    setSubmitting(true)
    setIngestError('')
    setIngestResult(null)
    try {
      const payload = {
        title: title.trim(),
        abstract: abstract.trim() || null,
        year: year ? Number(year) : null,
        venue: venue.trim() || null,
        doi: doi.trim() || null,
        arxiv_id: arxivId.trim() || null,
        topics: topics.split(',').map((item) => item.trim()).filter(Boolean),
        methodology: methodology.trim() || null,
        datasets: datasets.split(',').map((item) => item.trim()).filter(Boolean),
      }
      const created = await createPaper(payload)
      setIngestResult(created)
      setTitle('')
      setAbstract('')
      setDoi('')
      setArxivId('')
      void loadStatus()
    } catch (err) {
      setIngestError(err)
    } finally {
      setSubmitting(false)
    }
  }

  const runBatchSync = async () => {
    setSyncMessage('')
    setSyncError('')
    try {
      const res = await triggerBatchSync(50)
      setSyncMessage(
        `Processed ${res.processed ?? 0} paper(s) — Qdrant fixed: ${res.qdrant_fixed ?? 0}, Neo4j fixed: ${res.neo4j_fixed ?? 0}.`,
      )
      await loadStatus()
    } catch (err) {
      setSyncError(err)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">Ingest &amp; Synchronization</h1>
        <p className="mt-1 text-sm text-slate-500">
          Manually ingest papers into MongoDB, Qdrant, and Neo4j or monitor tri-database sync health.
        </p>
      </div>

      <section className="rounded-xl border border-slate-200 bg-white p-5">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-display text-lg font-semibold">Tri-Database Health &amp; Sync Status</h2>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={loadStatus}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <RefreshCw size={13} /> Refresh
            </button>
            <button
              type="button"
              onClick={runBatchSync}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-700"
            >
              Sync Pending Papers
            </button>
          </div>
        </div>

        {syncLoading ? (
          <LoadingState label="Checking database health and sync stats..." />
        ) : syncError ? (
          <ErrorState error={syncError} onRetry={loadStatus} />
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-lg bg-slate-50 p-3.5">
              <p className="text-xs text-slate-500">Databases</p>
              <div className="mt-2 flex flex-wrap gap-1.5 text-xs font-medium">
                {['mongodb', 'qdrant', 'neo4j'].map((db) => {
                  const up = health?.databases?.[db] === 'up'
                  return (
                    <span
                      key={db}
                      className={`rounded-full px-2 py-0.5 ${
                        up ? 'bg-emerald-100 text-emerald-800' : 'bg-rose-100 text-rose-800'
                      }`}
                    >
                      {db}: {up ? 'up' : 'down'}
                    </span>
                  )
                })}
              </div>
            </div>
            <div className="rounded-lg bg-slate-50 p-3.5">
              <p className="text-xs text-slate-500">Total Papers (MongoDB)</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">{stats?.total_papers ?? 0}</p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3.5">
              <p className="text-xs text-slate-500">Qdrant Synced / Pending</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">
                {stats?.qdrant_synced ?? 0}{' '}
                <span className="text-sm font-normal text-slate-500">
                  / {stats?.qdrant_pending ?? 0} pending
                </span>
              </p>
            </div>
            <div className="rounded-lg bg-slate-50 p-3.5">
              <p className="text-xs text-slate-500">Neo4j Synced / Pending</p>
              <p className="mt-1 text-2xl font-bold text-indigo-700">
                {stats?.neo4j_synced ?? 0}{' '}
                <span className="text-sm font-normal text-slate-500">
                  / {stats?.neo4j_pending ?? 0} pending
                </span>
              </p>
            </div>
          </div>
        )}
        {syncMessage && <p className="mt-3 text-sm text-emerald-700">{syncMessage}</p>}
      </section>

      <section className="rounded-xl border border-slate-200 bg-white p-6">
        <h2 className="mb-4 font-display text-lg font-semibold">Manual Paper Ingestion</h2>
        {ingestError && <div className="mb-4"><ErrorState error={ingestError} /></div>}
        {ingestResult && (
          <div className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-900">
            <p className="font-semibold">Paper ingested: {ingestResult.title}</p>
            <p className="mt-1 text-xs">
              Qdrant synced: {String(ingestResult.sync_status?.qdrant_synced)} | Neo4j synced:{' '}
              {String(ingestResult.sync_status?.neo4j_synced)}
            </p>
            {ingestResult.sync_status?.last_sync_error && (
              <p className="mt-1 text-xs text-amber-700">
                {ingestResult.sync_status.last_sync_error} The paper is saved and will sync
                automatically once the database is reachable (or use Sync now).
              </p>
            )}
            <Link
              to={`/papers/${ingestResult.id}`}
              className="mt-2 inline-block text-xs font-semibold text-indigo-700 hover:underline"
            >
              Open paper details &rarr;
            </Link>
          </div>
        )}

        <form onSubmit={submitPaper} className="space-y-4 text-sm">
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Title *</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Attention Is All You Need"
              className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">Abstract</label>
            <textarea
              rows={4}
              value={abstract}
              onChange={(e) => setAbstract(e.target.value)}
              placeholder="Paste paper abstract..."
              className="w-full rounded-lg border border-slate-200 p-3 outline-none focus:border-indigo-400"
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Year</label>
              <input
                type="number"
                value={year}
                onChange={(e) => setYear(e.target.value)}
                placeholder="2024"
                className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Venue</label>
              <input
                value={venue}
                onChange={(e) => setVenue(e.target.value)}
                placeholder="NeurIPS, ICML, CVPR"
                className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">DOI</label>
              <input
                value={doi}
                onChange={(e) => setDoi(e.target.value)}
                placeholder="10.48550/arXiv.1706.03762"
                className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">arXiv ID</label>
              <input
                value={arxivId}
                onChange={(e) => setArxivId(e.target.value)}
                placeholder="1706.03762"
                className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">
                Topics (comma-separated)
              </label>
              <input
                value={topics}
                onChange={(e) => setTopics(e.target.value)}
                placeholder="Deep Learning, NLP"
                className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold text-slate-600">Methodology</label>
              <input
                value={methodology}
                onChange={(e) => setMethodology(e.target.value)}
                placeholder="Self-Attention Transformer"
                className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
              />
            </div>
          </div>
          <div>
            <label className="mb-1 block text-xs font-semibold text-slate-600">
              Datasets (comma-separated)
            </label>
            <input
              value={datasets}
              onChange={(e) => setDatasets(e.target.value)}
              placeholder="ImageNet, WMT 2014"
              className="h-10 w-full rounded-lg border border-slate-200 px-3 outline-none focus:border-indigo-400"
            />
          </div>
          <button
            type="submit"
            disabled={submitting}
            className="rounded-lg bg-indigo-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
          >
            {submitting ? 'Ingesting...' : 'Ingest Paper'}
          </button>
        </form>
      </section>
    </div>
  )
}
