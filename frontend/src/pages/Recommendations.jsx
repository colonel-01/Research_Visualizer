import { useCallback, useEffect, useRef, useState } from 'react'
import { Bookmark, ThumbsDown, ThumbsUp } from 'lucide-react'
import { addBookmark } from '../api/bookmarks'
import {
  getRecommendations,
  getTrending,
  sendRecommendationFeedback,
} from '../api/recommendations'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

const OBJECT_ID_RE = /^[a-f0-9]{24}$/i
const DEBOUNCE_MS = 400

export default function Recommendations() {
  const { userId } = useUser()
  const validUser = OBJECT_ID_RE.test(userId || '')
  const [papers, setPapers] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [statusMessage, setStatusMessage] = useState('')
  const requestRef = useRef(0)

  const load = useCallback(() => {
    const requestId = ++requestRef.current
    setLoading(true)
    setError('')
    const request = validUser ? getRecommendations(userId, 20) : getTrending(undefined, 20)
    request
      .then((data) => {
        if (requestRef.current === requestId) setPapers(Array.isArray(data) ? data : [])
      })
      .catch((err) => {
        if (requestRef.current === requestId) setError(err)
      })
      .finally(() => {
        if (requestRef.current === requestId) setLoading(false)
      })
  }, [userId, validUser])

  // Debounce so typing a user ID in the header doesn't fire a request per keystroke
  useEffect(() => {
    const timer = setTimeout(load, DEBOUNCE_MS)
    return () => {
      clearTimeout(timer)
      requestRef.current += 1 // ignore any in-flight response for the old ID
    }
  }, [load])

  const feedback = async (paperId, value) => {
    if (!validUser) return
    setStatusMessage('')
    try {
      await sendRecommendationFeedback({ user_id: userId, paper_id: paperId, feedback: value })
      if (value === 'save') {
        await addBookmark({ user_id: userId, paper_id: paperId, tags: [] })
        setStatusMessage('Paper saved to your bookmarks.')
      } else if (value === 'dislike') {
        setPapers((current) => current.filter((p) => (p.id || p.paper_id) !== paperId))
        setStatusMessage('Feedback recorded — paper hidden from recommendations.')
      } else {
        setStatusMessage('Feedback recorded.')
      }
    } catch (err) {
      setStatusMessage(err?.message || 'Could not record feedback.')
    }
  }

  const personalizedCount = papers.filter((p) => p.reason === 'personalized').length

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Recommendations</h1>
        <p className="mt-1 text-sm text-slate-500">
          {validUser
            ? 'Personalized using semantic profile vectors, reading history, and citation graph signals.'
            : 'Showing trending papers. Enter a valid 24-character user ID in the top bar for personalized picks.'}
        </p>
        {validUser && !loading && !error && papers.length > 0 && personalizedCount < papers.length && (
          <p className="mt-1 text-xs text-slate-400">
            {personalizedCount} personalized, {papers.length - personalizedCount} trending. Read or
            bookmark more papers to improve personalization.
          </p>
        )}
      </div>
      {userId && !validUser && (
        <p className="text-sm text-amber-700">
          “{userId}” is not a valid user ID (expected 24 hex characters).
        </p>
      )}
      {statusMessage && <p className="text-sm text-emerald-700">{statusMessage}</p>}
      {loading ? (
        <LoadingState label="Loading recommendations..." />
      ) : error ? (
        <ErrorState error={error} onRetry={load} />
      ) : papers.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {papers.map((paper) => {
            const id = paper.id || paper.paper_id
            return (
              <PaperCard
                key={id}
                paper={paper}
                score={paper.recommendation_score ?? paper.score}
                actions={
                  <div className="flex items-center gap-1">
                    {paper.reason === 'trending' && (
                      <span className="mr-1 rounded-full bg-amber-50 px-2 py-0.5 text-xs font-medium text-amber-700">
                        Trending
                      </span>
                    )}
                    {validUser && (
                      <>
                        <button
                          type="button"
                          onClick={() => feedback(id, 'like')}
                          title="Like"
                          className="rounded-lg p-2 text-slate-400 hover:bg-emerald-50 hover:text-emerald-700"
                        >
                          <ThumbsUp size={16} />
                        </button>
                        <button
                          type="button"
                          onClick={() => feedback(id, 'dislike')}
                          title="Dislike"
                          className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-700"
                        >
                          <ThumbsDown size={16} />
                        </button>
                        <button
                          type="button"
                          onClick={() => feedback(id, 'save')}
                          title="Save to bookmarks"
                          className="rounded-lg p-2 text-slate-400 hover:bg-indigo-50 hover:text-indigo-700"
                        >
                          <Bookmark size={16} />
                        </button>
                      </>
                    )}
                  </div>
                }
              />
            )
          })}
        </div>
      ) : (
        <EmptyState
          title="No papers yet"
          text="Ingest some papers from the Ingest & Sync page and they will show up here."
        />
      )}
    </div>
  )
}
