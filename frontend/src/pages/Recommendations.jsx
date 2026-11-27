import { useCallback, useEffect, useState } from 'react'
import { ThumbsDown, ThumbsUp, Bookmark } from 'lucide-react'
import { getRecommendations, sendRecommendationFeedback } from '../api/recommendations'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Recommendations() {
  const { userId } = useUser()
  const [papers, setPapers] = useState([])
  const [loading, setLoading] = useState(Boolean(userId))
  const [error, setError] = useState('')

  const load = useCallback(() => {
    if (!userId) return
    setLoading(true); setError('')
    getRecommendations(userId, 20).then(setPapers).catch(setError).finally(() => setLoading(false))
  }, [userId])
  useEffect(() => {
    if (!userId) return
    let active = true
    getRecommendations(userId, 20)
      .then((data) => active && setPapers(data))
      .catch((err) => active && setError(err))
      .finally(() => active && setLoading(false))
    return () => { active = false }
  }, [userId])

  const feedback = async (paperId, value) => {
    if (!userId) return
    try { await sendRecommendationFeedback({ user_id: userId, paper_id: paperId, feedback: value }) }
    catch (err) { setError(err) }
  }

  if (!userId) return <EmptyState title="User ID required" text="Enter a MongoDB user ID in the top navigation to load recommendations." />
  if (loading) return <LoadingState label="Loading personalized recommendations..." />
  if (error) return <ErrorState error={error} onRetry={load} />

  return (
    <div className="space-y-5">
      <div><h1 className="text-2xl font-bold">Recommendations</h1><p className="mt-1 text-sm text-slate-500">Personalized using the existing recommendation service.</p></div>
      {papers.length ? <div className="grid gap-4 lg:grid-cols-2">{papers.map((paper) => {
        const id = paper.id || paper.paper_id
        return <PaperCard key={id} paper={paper} score={paper.score} actions={
          <div className="flex gap-1">
            <button type="button" onClick={() => feedback(id, 'like')} title="Like" className="rounded-lg p-2 text-slate-400 hover:bg-emerald-50 hover:text-emerald-700"><ThumbsUp size={16} /></button>
            <button type="button" onClick={() => feedback(id, 'dislike')} title="Dislike" className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-700"><ThumbsDown size={16} /></button>
            <button type="button" onClick={() => feedback(id, 'save')} title="Save" className="rounded-lg p-2 text-slate-400 hover:bg-indigo-50 hover:text-indigo-700"><Bookmark size={16} /></button>
          </div>
        } />
      })}</div> : <EmptyState title="No recommendations" text="This user currently has no personalized recommendations." />}
    </div>
  )
}
