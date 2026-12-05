import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Clock } from 'lucide-react'
import { getReadingHistory } from '../api/users'
import { getPaper } from '../api/papers'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function ReadingHistory() {
  const { userId } = useUser()
  const [entries, setEntries] = useState([])
  const [loading, setLoading] = useState(Boolean(userId))
  const [error, setError] = useState('')

  useEffect(() => {
    if (!userId) return undefined
    let active = true
    getReadingHistory(userId, 100)
      .then(async (history) => {
        const records = await Promise.all(
          history.map(async (entry) => {
            try {
              return { entry, paper: await getPaper(entry.paper_id) }
            } catch {
              return { entry, paper: null }
            }
          }),
        )
        if (active) {
          setError('')
          setEntries(records)
        }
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
  }, [userId])

  if (!userId) {
    return (
      <EmptyState
        title="User ID required"
        text="Enter a MongoDB user ID in the top navigation to view reading history."
      />
    )
  }
  if (loading) return <LoadingState label="Loading reading history..." />
  if (error) return <ErrorState error={error} />
  if (!entries.length) {
    return (
      <EmptyState
        title="No reading history"
        text="No paper views are recorded for this user."
      />
    )
  }

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Reading history</h1>
        <p className="mt-1 text-sm text-slate-500">Most-recent first.</p>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {entries.map(({ entry, paper }) =>
          paper ? (
            <div key={entry._id || entry.paper_id}>
              <PaperCard paper={paper} />
              {entry.read_at && (
                <p className="mt-2 inline-flex items-center gap-1 px-1 text-xs text-slate-400">
                  <Clock size={12} /> {new Date(entry.read_at).toLocaleString()}
                </p>
              )}
            </div>
          ) : (
            <Link
              key={entry.paper_id}
              to={`/papers/${entry.paper_id}`}
              className="rounded-xl border border-slate-200 bg-white p-5 text-sm font-semibold text-indigo-700"
            >
              Paper {entry.paper_id}
            </Link>
          ),
        )}
      </div>
    </div>
  )
}
