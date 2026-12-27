import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Bot, GitBranch, Search } from 'lucide-react'
import { getHealth, listPapers } from '../api/papers'
import { listTopics } from '../api/topics'
import { getTrending } from '../api/recommendations'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Dashboard() {
  const [papers, setPapers] = useState([])
  const [topics, setTopics] = useState([])
  const [trending, setTrending] = useState([])
  const [health, setHealth] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const { userId } = useUser()

  const loadDashboard = useCallback(async () => {
    setLoading(true)
    setError('')
    const [paperRes, topicRes, trendingRes, healthRes] = await Promise.allSettled([
      listPapers({ limit: 6 }),
      listTopics({ limit: 12 }),
      getTrending(undefined, 6),
      getHealth(),
    ])

    if (paperRes.status === 'fulfilled') setPapers(paperRes.value)
    if (topicRes.status === 'fulfilled') setTopics(topicRes.value)
    if (trendingRes.status === 'fulfilled') setTrending(trendingRes.value)
    if (healthRes.status === 'fulfilled') setHealth(healthRes.value)

    if (
      paperRes.status === 'rejected' &&
      topicRes.status === 'rejected' &&
      trendingRes.status === 'rejected'
    ) {
      setError(paperRes.reason)
    }
    setLoading(false)
  }, [])

  useEffect(() => {
    let active = true
    Promise.allSettled([
      listPapers({ limit: 6 }),
      listTopics({ limit: 12 }),
      getTrending(undefined, 6),
      getHealth(),
    ]).then(([paperRes, topicRes, trendingRes, healthRes]) => {
      if (!active) return
      if (paperRes.status === 'fulfilled') setPapers(paperRes.value)
      if (topicRes.status === 'fulfilled') setTopics(topicRes.value)
      if (trendingRes.status === 'fulfilled') setTrending(trendingRes.value)
      if (healthRes.status === 'fulfilled') setHealth(healthRes.value)
      if (
        paperRes.status === 'rejected' &&
        topicRes.status === 'rejected' &&
        trendingRes.status === 'rejected'
      ) {
        setError(paperRes.reason)
      }
      setLoading(false)
    })
    return () => {
      active = false
    }
  }, [])

  if (loading) return <LoadingState label="Loading research overview..." />
  if (error) return <ErrorState error={error} onRetry={loadDashboard} />

  return (
    <div className="space-y-8">
      <section className="relative overflow-hidden rounded-2xl bg-ink-950 px-6 py-8 text-ink-100 sm:px-10 sm:py-10">
        <svg
          aria-hidden="true"
          viewBox="0 0 400 200"
          className="pointer-events-none absolute -right-10 top-0 h-full w-[60%] opacity-60"
        >
          <g stroke="#42a295" strokeOpacity="0.35" strokeWidth="1">
            <path d="M40 150 120 60 210 110 300 40 370 120 260 170 120 60" fill="none" />
            <path d="M210 110 260 170M300 40 370 120M40 150 260 170" fill="none" />
          </g>
          {[
            [40, 150, 5, '#e4eeec'],
            [120, 60, 7, '#42a295'],
            [210, 110, 9, '#f2c14e'],
            [300, 40, 6, '#e4eeec'],
            [370, 120, 5, '#42a295'],
            [260, 170, 6, '#72c0b4'],
          ].map(([cx, cy, r, fill]) => (
            <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} fill={fill} />
          ))}
        </svg>
        <div className="relative flex flex-wrap items-end justify-between gap-6">
          <div className="max-w-xl">
            <p className="text-[11px] font-semibold uppercase tracking-[0.2em] text-marker">
              Research workspace
            </p>
            <h1 className="mt-3 !text-white">Discover, connect, and understand</h1>
            <p className="mt-3 text-sm leading-6 text-ink-300">
              Search the literature semantically, follow citations through the knowledge graph,
              and ask grounded questions about the papers in your collection.
            </p>
          </div>

          {health?.databases && (
            <div className="flex flex-wrap gap-2 text-xs font-medium">
              {['mongodb', 'qdrant', 'neo4j'].map((db) => {
                const up = health.databases[db] === 'up'
                return (
                  <span
                    key={db}
                    title={health.issues?.[db] || ''}
                    className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 ${
                      up
                        ? 'border-emerald-400/30 bg-emerald-400/10 text-emerald-200'
                        : 'border-rose-400/40 bg-rose-400/10 text-rose-200'
                    }`}
                  >
                    <span className="relative flex h-2 w-2">
                      {up && (
                        <span className="absolute inset-0 animate-ping rounded-full bg-emerald-400 opacity-60" />
                      )}
                      <span
                        className={`relative h-2 w-2 rounded-full ${up ? 'bg-emerald-400' : 'bg-rose-400'}`}
                      />
                    </span>
                    {db}
                  </span>
                )
              })}
            </div>
          )}
        </div>
      </section>
      {health?.issues && Object.values(health.issues).length > 0 && (
        <div className="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          {Object.values(health.issues).map((msg) => (
            <p key={msg}>{msg}</p>
          ))}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-3">
        {[
          { to: '/search', icon: Search, title: 'Discover papers', text: 'Text, semantic, or hybrid search' },
          { to: '/graph', icon: GitBranch, title: 'Explore graph', text: 'Navigate papers and collaborations' },
          { to: '/assistant', icon: Bot, title: 'Ask the assistant', text: 'Grounded answers from retrieved papers' },
        ].map(({ to, icon: Icon, title, text }, index) => (
          <Link
            key={to}
            to={to}
            className="group flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-5 transition hover:-translate-y-0.5 hover:border-indigo-200"
          >
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700 transition group-hover:bg-indigo-600 group-hover:text-white">
              <Icon size={20} />
            </span>
            <div className="flex-1">
              <p className="font-display text-base font-semibold text-slate-900">{title}</p>
              <p className="mt-0.5 text-xs text-slate-500">{text}</p>
            </div>
            <span className="font-mono text-xs text-slate-300">0{index + 1}</span>
          </Link>
        ))}
      </div>

      {topics.length > 0 && (
        <section>
          <h2 className="mb-3 font-display text-xl font-semibold">Research topics</h2>
          <div className="flex flex-wrap gap-2">
            {topics.map((topic) => (
              <Link
                key={topic.id}
                to={`/search?topic=${encodeURIComponent(topic.name)}`}
                className="rounded-full border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 hover:border-indigo-300 hover:text-indigo-700"
              >
                {topic.name}{' '}
                <span className="ml-1 text-xs text-slate-400">{topic.paper_count}</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-display text-xl font-semibold">Recently available papers</h2>
          <Link to="/search" className="text-sm font-semibold text-indigo-700">
            View all
          </Link>
        </div>
        {papers.length ? (
          <div className="grid gap-4 lg:grid-cols-2">
            {papers.map((paper) => (
              <PaperCard key={paper.id} paper={paper} />
            ))}
          </div>
        ) : (
          <EmptyState
            title="No papers available"
            text="The paper collection is currently empty."
          />
        )}
      </section>

      {trending.length > 0 && (
        <section>
          <h2 className="mb-3 font-display text-xl font-semibold">Trending</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            {trending.map((paper) => (
              <PaperCard key={paper.id || paper.paper_id} paper={paper} />
            ))}
          </div>
        </section>
      )}

      {!userId && (
        <p className="text-xs text-slate-500">
          Set a MongoDB user ID in the top bar to enable personalized recommendations and
          user-specific actions.
        </p>
      )}
    </div>
  )
}
