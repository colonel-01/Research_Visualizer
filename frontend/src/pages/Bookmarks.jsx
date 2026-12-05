import { useCallback, useEffect, useState } from 'react'
import { Trash2 } from 'lucide-react'
import { listBookmarks, removeBookmark } from '../api/bookmarks'
import { getPaper } from '../api/papers'
import useUser from '../hooks/useUser'
import PaperCard from '../components/papers/PaperCard'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

export default function Bookmarks() {
  const { userId } = useUser()
  const [papers, setPapers] = useState([])
  const [loading, setLoading] = useState(Boolean(userId))
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    if (!userId) return
    setLoading(true)
    setError('')
    try {
      const bookmarks = await listBookmarks(userId, { limit: 100 })
      const paperResults = await Promise.all(
        bookmarks.map(async (bookmark) => {
          try {
            return { ...(await getPaper(bookmark.paper_id)), bookmarkId: bookmark.id, bookmark }
          } catch {
            return null
          }
        }),
      )
      setPapers(paperResults.filter(Boolean))
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }, [userId])

  useEffect(() => {
    if (!userId) return undefined
    let active = true
    const fetchBookmarks = async () => {
      try {
        const bookmarks = await listBookmarks(userId, { limit: 100 })
        const paperResults = await Promise.all(
          bookmarks.map(async (bookmark) => {
            try {
              return { ...(await getPaper(bookmark.paper_id)), bookmarkId: bookmark.id, bookmark }
            } catch {
              return null
            }
          }),
        )
        if (active) {
          setError('')
          setPapers(paperResults.filter(Boolean))
        }
      } catch (err) {
        if (active) setError(err)
      } finally {
        if (active) setLoading(false)
      }
    }
    void fetchBookmarks()
    return () => {
      active = false
    }
  }, [userId])

  const remove = async (paperId) => {
    try {
      await removeBookmark(userId, paperId)
      setPapers((current) => current.filter((paper) => paper.id !== paperId))
    } catch (err) {
      setError(err)
    }
  }

  if (!userId) {
    return (
      <EmptyState
        title="User ID required"
        text="Enter a MongoDB user ID in the top navigation to view and manage bookmarks."
      />
    )
  }
  if (loading) return <LoadingState label="Loading bookmarks..." />
  if (error) return <ErrorState error={error} onRetry={load} />

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">Bookmarks</h1>
        <p className="mt-1 text-sm text-slate-500">{papers.length} saved paper(s)</p>
      </div>
      {papers.length ? (
        <div className="grid gap-4 lg:grid-cols-2">
          {papers.map((paper) => (
            <PaperCard
              key={paper.id}
              paper={paper}
              actions={
                <button
                  type="button"
                  onClick={() => remove(paper.id)}
                  className="rounded-lg p-2 text-slate-400 hover:bg-red-50 hover:text-red-700"
                  title="Remove bookmark"
                >
                  <Trash2 size={16} />
                </button>
              }
            />
          ))}
        </div>
      ) : (
        <EmptyState
          title="No bookmarks"
          text="No papers are currently bookmarked for this user."
        />
      )}
    </div>
  )
}
