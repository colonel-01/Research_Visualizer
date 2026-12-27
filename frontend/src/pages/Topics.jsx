import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { getTopic, listTopics } from '../api/topics'
import { listPapers } from '../api/papers'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Topics() {
  const [topics, setTopics] = useState([])
  const [selected, setSelected] = useState(null)
  const [papers, setPapers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [detailError, setDetailError] = useState('')
  const selectionRef = useRef(null)

  useEffect(() => {
    let active = true
    listTopics({ limit: 50 })
      .then((data) => {
        if (active) setTopics(data)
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

  const selectTopic = async (topic) => {
    selectionRef.current = topic.id
    setSelected(topic)
    setPapers([])
    setDetailError('')
    try {
      const [detail, paperData] = await Promise.all([
        getTopic(topic.id),
        listPapers({ topic: topic.name, limit: 20 }),
      ])
      if (selectionRef.current !== topic.id) return // a newer click won
      setSelected(detail)
      setPapers(paperData)
    } catch (err) {
      // Show inline: a failed detail fetch shouldn't replace the whole page
      if (selectionRef.current === topic.id) setDetailError(err)
    }
  }

  if (loading) return <LoadingState />
  if (error) return <ErrorState error={error} />

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Topics</h1>
        <p className="mt-1 text-sm text-slate-500">
          Browse actual topic metadata and associated papers.
        </p>
      </div>
      <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,1fr)]">
        <div className="space-y-2">
          {topics.length ? (
            topics.map((topic) => (
              <button
                key={topic.id}
                type="button"
                onClick={() => selectTopic(topic)}
                className={`w-full rounded-lg border p-3 text-left ${selected?.id === topic.id
                    ? 'border-indigo-300 bg-indigo-50'
                    : 'border-slate-200 bg-white'
                  }`}
              >
                <p className="font-semibold">{topic.name}</p>
                <p className="mt-1 text-xs text-slate-500">{topic.paper_count} papers</p>
              </button>
            ))
          ) : (
            <EmptyState title="No topics" />
          )}
        </div>
        <section className="rounded-xl border border-slate-200 bg-white p-5">
          {selected ? (
            <>
              <h2 className="font-display text-xl font-semibold">{selected.name}</h2>
              {detailError && (
                <div className="mt-3">
                  <ErrorState error={detailError} onRetry={() => selectTopic(selected)} />
                </div>
              )}
              {selected.description && (
                <p className="mt-2 text-sm text-slate-600">{selected.description}</p>
              )}
              <h3 className="mt-5 text-sm font-semibold">Associated papers</h3>
              {papers.length ? (
                <div className="mt-3 space-y-2">
                  {papers.map((paper) => (
                    <Link
                      key={paper.id}
                      to={`/papers/${paper.id}`}
                      className="block rounded-lg border border-slate-100 p-3 text-sm font-medium text-slate-800 hover:border-indigo-200"
                    >
                      {paper.title}
                    </Link>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-sm text-slate-500">No associated papers returned.</p>
              )}
            </>
          ) : (
            <EmptyState title="Select a topic" />
          )}
        </section>
      </div>
    </div>
  )
}
