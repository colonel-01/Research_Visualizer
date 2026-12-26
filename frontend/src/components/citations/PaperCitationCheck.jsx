import { useState } from 'react'
import { verifyPaperCitations } from '../../api/scholar'
import { ErrorState } from '../common/States'
import { CitationStatus, CitingPapers } from './Citations'

// Cited-by verification for one project paper. Runs only when asked, so
// opening a paper doesn't use up the free OpenAlex allowance.
export default function PaperCitationCheck({ paperId }) {
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const run = async () => {
    setBusy(true)
    setError('')
    try {
      setResult(await verifyPaperCitations(paperId))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display text-xl font-semibold">Cited-by verification</h2>
          <p className="mt-1 text-sm text-slate-500">
            Compare this paper&apos;s citation count with OpenAlex and Crossref, and see who cites it.
          </p>
        </div>
        <button
          type="button"
          onClick={run}
          disabled={busy}
          className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700"
        >
          {busy ? 'Checking...' : result ? 'Check again' : 'Verify citations'}
        </button>
      </div>
      {error && (
        <div className="mt-4">
          <ErrorState error={error} onRetry={run} />
        </div>
      )}
      {result && (
        <div className="mt-5 space-y-5">
          <dl className="flex flex-wrap items-end gap-x-10 gap-y-4">
            {[
              ['In this project', result.stored_count],
              ['OpenAlex', result.openalex_count],
              ['Crossref', result.crossref_count],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-xs text-slate-500">{label}</dt>
                <dd className="mt-1 text-2xl font-semibold">{value ?? 'Not listed'}</dd>
              </div>
            ))}
            <CitationStatus status={result.status} />
          </dl>
          {result.citing && <CitingPapers data={result.citing} />}
        </div>
      )}
    </section>
  )
}
