import { useCallback, useEffect, useState } from 'react'
import { Bookmark, ThumbsDown, ThumbsUp } from 'lucide-react'
import { addBookmark } from '../api/bookmarks'
import { getRecommendations, sendRecommendationFeedback } from '../api/recommendations'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Recommendations() {
  const { userId } = useUser()
  const [papers, setPapers] = useState([])
  const [loading, setLoading] = useState(Boolean(userId))
  const [error, setError] = useState('')
  const [statusMessage, setStatusMessage] = useState('')

  const load = useCallback(() => {
    if (!userId) return
    setLoading(true)
    setError('')
    getRecommendations(userId, 20)
      .then(setPapers)
      .catch(setError)
      .finally(() => setLoading(false))
  }, [userId])

  useEffect(() => {
    if (!userId) return undefined
    let active = true
    getRecommendations(userId, 20)
      .then((data) => {
        if (active) {
          setError('')
          setPapers(data)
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

  const feedback = async (paperId, value) => {
    if (!userId) return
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
      setError(err)
    }
  }

  if (!userId) {
    return (
      <EmptyState
        title="User ID required"
        text="Enter a MongoDB user ID in the top navigation to load recommendations."
      />
    )
  }
  if (loading) return <LoadingState label="Loading personalized recommendations..." />
  if (error) return <ErrorState error={error} onRetry={load} />

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Recommendations</h1>
        <p className="mt-1 text-sm text-slate-500">
          Personalized using semantic profile vectors, reading history, and citation graph signals.
        </p>
      </div>
      {statusMessage && <p className="text-sm text-emerald-700">{statusMessage}</p>}
      {papers.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {papers.map((paper) => {
            const id = paper.id || paper.paper_id
            return (
              <PaperCard
                key={id}
                paper={paper}
                score={paper.recommendation_score ?? paper.score}
                actions={
                  <div className="flex gap-1">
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
                  </div>
                }
              />
            )
          })}
        </div>
      ) : (
        <EmptyState
          title="No recommendations"
          text="This user currently has no personalized recommendations."
        />
      )}
    </div>
  )
}
