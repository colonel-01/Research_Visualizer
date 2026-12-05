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
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <p className="text-sm font-medium text-indigo-600">Research workspace</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-950">
            Discover, connect, and understand
          </h1>
        </div>

        {health?.databases && (
          <div className="flex flex-wrap gap-2 text-xs font-medium">
            {['mongodb', 'qdrant', 'neo4j'].map((db) => {
              const up = health.databases[db] === 'up'
              return (
                <span
                  key={db}
                  className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                    up
                      ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                      : 'border-rose-200 bg-rose-50 text-rose-700'
                  }`}
                >
                  <span
                    className={`h-2 w-2 rounded-full ${up ? 'bg-emerald-500' : 'bg-rose-500'}`}
                  />
                  {db}
                </span>
              )
            })}
          </div>
        )}
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        {[
          { to: '/search', icon: Search, title: 'Discover papers', text: 'Text, semantic, or hybrid search' },
          { to: '/graph', icon: GitBranch, title: 'Explore graph', text: 'Navigate papers and collaborations' },
          { to: '/assistant', icon: Bot, title: 'Ask the assistant', text: 'Grounded answers from retrieved papers' },
        ].map(({ to, icon: Icon, title, text }) => (
          <Link
            key={to}
            to={to}
            className="flex items-center gap-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm hover:border-indigo-200"
          >
            <span className="flex h-10 w-10 items-center justify-center rounded-lg bg-indigo-50 text-indigo-700">
              <Icon size={20} />
            </span>
            <div>
              <p className="font-semibold text-slate-900">{title}</p>
              <p className="mt-0.5 text-xs text-slate-500">{text}</p>
            </div>
          </Link>
        ))}
      </div>

      {topics.length > 0 && (
        <section>
          <h2 className="mb-3 text-lg font-semibold">Research topics</h2>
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
          <h2 className="text-lg font-semibold">Recently available papers</h2>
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
          <h2 className="mb-3 text-lg font-semibold">Trending</h2>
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
