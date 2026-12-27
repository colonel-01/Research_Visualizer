import { Fragment, useCallback, useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { Check, ChevronDown, ExternalLink, RefreshCw, Trash2, TriangleAlert } from 'lucide-react'
import {
  addScholarPapers,
  deleteScholarProfile,
  getCitingPapers,
  getScholarProfile,
  importScholarProfile,
  listScholarProfiles,
  verifyScholarProfile,
} from '../api/scholar'
import { CitationStatus, CitingPapers } from '../components/citations/Citations'
import { EmptyState, ErrorState, LoadingState } from '../components/common/States'

const METRICS = [
  ['citations', 'Citations', 'Total times the listed papers were cited'],
  ['h_index', 'h-index', 'The largest h where h papers have at least h citations each'],
  ['i10_index', 'i10-index', 'Papers with at least 10 citations'],
]

const secondary =
  'inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50'
const primary =
  'inline-flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700'

export default function ScholarProfiles() {
  const { scholarId } = useParams()
  return scholarId ? <Profile key={scholarId} scholarId={scholarId} /> : <ProfileList />
}

function ProfileList() {
  const navigate = useNavigate()
  const [link, setLink] = useState('')
  const [profiles, setProfiles] = useState(null)
  const [error, setError] = useState('')
  const [importError, setImportError] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(
    () => listScholarProfiles().then(setProfiles).catch(setError),
    [],
  )
  useEffect(() => {
    void load()
  }, [load])

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setImportError('')
    try {
      const profile = await importScholarProfile(link)
      navigate(`/scholar/${profile.scholar_id}`)
    } catch (err) {
      setImportError(err)
      setBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1>Scholar profiles</h1>
        <p className="mt-2 text-sm text-slate-500">
          Import a researcher&apos;s public Google Scholar profile, check its citation metrics and add
          the papers to your collection.
        </p>
      </div>

      <form onSubmit={submit} className="rounded-xl border border-slate-200 bg-white p-5">
        <label htmlFor="scholar-link" className="text-sm font-semibold text-slate-800">
          Google Scholar profile link
        </label>
        <div className="mt-2 flex flex-col gap-3 sm:flex-row">
          <input
            id="scholar-link"
            value={link}
            onChange={(e) => setLink(e.target.value)}
            required
            placeholder="https://scholar.google.com/citations?user=..."
            className="h-11 min-w-0 flex-1 rounded-lg border border-slate-200 px-3.5 text-sm"
          />
          <button type="submit" disabled={busy} className={`${primary} h-11 justify-center`}>
            {busy ? 'Importing...' : 'Import profile'}
          </button>
        </div>
        <p className="mt-2 text-xs text-slate-500">
          Open the person&apos;s profile on Google Scholar and copy the address. Names can&apos;t be
          searched here because Google Scholar doesn&apos;t allow apps to do that.
        </p>
        {importError && (
          <div className="mt-4">
            <ErrorState error={importError} />
          </div>
        )}
      </form>

      {error ? (
        <ErrorState
          error={error}
          onRetry={() => {
            setError('')
            void load()
          }}
        />
      ) : !profiles ? (
        <LoadingState label="Loading profiles..." />
      ) : profiles.length ? (
        <ul className="divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
          {profiles.map((p) => (
            <li key={p.scholar_id}>
              <Link
                to={`/scholar/${p.scholar_id}`}
                className="flex flex-wrap items-center justify-between gap-4 px-5 py-4 hover:bg-slate-50"
              >
                <span>
                  <span className="block font-display text-lg font-semibold">{p.name}</span>
                  <span className="text-sm text-slate-500">{p.affiliation}</span>
                </span>
                <span className="flex gap-6 text-sm text-slate-600">
                  {METRICS.map(([key, label]) => (
                    <span key={key}>
                      {label} <strong className="text-slate-900">{p.metrics.all[key]}</strong>
                    </span>
                  ))}
                </span>
              </Link>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState title="No profiles yet" text="Paste a profile link above to import the first one." />
      )}
    </div>
  )
}

function Profile({ scholarId }) {
  const navigate = useNavigate()
  const [profile, setProfile] = useState(null)
  const [error, setError] = useState('')
  const [actionError, setActionError] = useState('')
  const [busy, setBusy] = useState('') // '', 'refresh', 'verify', 'add', 'delete'
  const [message, setMessage] = useState('')
  const mounted = useRef(true)

  const load = useCallback(
    () => getScholarProfile(scholarId).then(setProfile).catch(setError),
    [scholarId],
  )
  useEffect(() => {
    mounted.current = true
    void load()
    return () => {
      mounted.current = false
    }
  }, [load])

  const run = async (name, action) => {
    setBusy(name)
    setActionError('')
    setMessage('')
    try {
      await action()
    } catch (err) {
      setActionError(err)
    } finally {
      setBusy('')
    }
  }

  const refresh = () =>
    run('refresh', async () => {
      const before = profile.fetched_at
      const next = await importScholarProfile(scholarId)
      setProfile(next)
      setMessage(
        next.fetched_at === before
          ? 'This profile was imported less than an hour ago, so it is already current.'
          : 'Profile updated from Google Scholar.',
      )
    })

  const verify = () =>
    run('verify', async () => {
      setProfile(await verifyScholarProfile(scholarId))
      setMessage('Every cited-by count was checked against OpenAlex and Crossref.')
    })

  const addPapers = () =>
    run('add', async () => {
      let added = 0
      let linked = 0
      let step
      do {
        step = await addScholarPapers(scholarId)
        added += step.added
        linked += step.already_in_project
        if (!mounted.current) return
        setProfile(step.profile)
        setMessage(`Adding papers: ${step.remaining} left...`)
      } while (step.remaining > 0 && step.added + step.already_in_project > 0)
      setMessage(
        `${added} papers added${linked ? `, ${linked} already in your collection` : ''}.` +
          (step.failed.length ? ` Could not add: ${step.failed.join('; ')}.` : ''),
      )
    })

  const remove = () => {
    if (!window.confirm('Remove this saved profile? Papers you added stay in your collection.')) return
    void run('delete', async () => {
      await deleteScholarProfile(scholarId)
      navigate('/scholar')
    })
  }

  if (error) return <ErrorState error={error} />
  if (!profile) return <LoadingState label="Loading profile..." />

  const allInProject = profile.papers_in_project >= profile.unique_papers
  const since = profile.metrics.recent_since

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-5">
        <div>
          <Link to="/scholar" className="text-sm font-medium text-indigo-700 hover:underline">
            All profiles
          </Link>
          <h1 className="mt-2">{profile.name}</h1>
          <p className="mt-2 text-sm text-slate-600">
            {profile.affiliation}
            {profile.verified_email_domain && ` (verified email at ${profile.verified_email_domain})`}
          </p>
          {profile.interests.length > 0 && (
            <p className="mt-1 text-sm text-slate-500">{profile.interests.join(', ')}</p>
          )}
          <a
            href={profile.profile_url}
            target="_blank"
            rel="noreferrer"
            className="mt-2 inline-flex items-center gap-1 text-sm text-indigo-700 hover:underline"
          >
            Open on Google Scholar <ExternalLink size={13} />
          </a>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={refresh} disabled={!!busy} className={secondary}>
            <RefreshCw size={14} className={busy === 'refresh' ? 'animate-spin' : ''} /> Refresh
          </button>
          <button type="button" onClick={verify} disabled={!!busy} className={secondary}>
            <Check size={14} /> {busy === 'verify' ? 'Verifying...' : 'Verify citations'}
          </button>
          <button type="button" onClick={addPapers} disabled={!!busy || allInProject} className={primary}>
            {busy === 'add' ? 'Adding...' : allInProject ? 'All papers added' : 'Add papers to collection'}
          </button>
          <button
            type="button"
            onClick={remove}
            disabled={!!busy}
            className={secondary}
            title="Remove saved profile"
            aria-label="Remove saved profile"
          >
            <Trash2 size={14} />
          </button>
        </div>
      </div>

      <p role="status" className="text-sm text-emerald-700 empty:hidden">{message}</p>
      {actionError && <ErrorState error={actionError} />}

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)]">
        <Metrics profile={profile} since={since} />
        <YearChart data={profile.citations_per_year} />
      </div>

      <Papers profile={profile} />

      <p className="text-xs leading-5 text-slate-500">
        Imported from Google Scholar on {new Date(profile.fetched_at).toLocaleString()}.
        {profile.verified_at &&
          ` Citations checked on ${new Date(profile.verified_at).toLocaleString()}.`}
      </p>
    </div>
  )
}

const CHECKS = {
  match: ['Matches', 'text-emerald-700', Check],
  mismatch: ['Differs', 'text-amber-700', TriangleAlert],
  partial: ['Only first 100 papers available', 'text-slate-500', TriangleAlert],
  unavailable: ['Not reported', 'text-slate-500', TriangleAlert],
}

function Metrics({ profile, since }) {
  const checks = Object.fromEntries(profile.checks.map((c) => [c.metric, c]))
  return (
    <section className="rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="font-display text-lg font-semibold">Citation metrics</h2>
      <div className="relative mt-3 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-slate-500">
            <tr>
              <th className="py-2 pr-3 font-medium"><span className="sr-only">Metric</span></th>
              <th className="py-2 pr-3 font-medium">Google Scholar</th>
              {since && <th className="py-2 pr-3 font-medium">Since {since}</th>}
              <th className="py-2 pr-3 font-medium">Recalculated</th>
              <th className="py-2 font-medium">OpenAlex and Crossref</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 tabular-nums">
            {METRICS.map(([key, label, help]) => {
              const check = checks[key]
              const [text, tone, Icon] = CHECKS[check.status]
              return (
                <tr key={key}>
                  <th scope="row" title={help} className="py-3 pr-3 font-medium text-slate-700">{label}</th>
                  <td className="py-3 pr-3 text-2xl font-semibold">{profile.metrics.all[key]}</td>
                  {since && <td className="py-3 pr-3">{profile.metrics.recent[key]}</td>}
                  <td className="py-3 pr-3">
                    {check.calculated}
                    <span className={`ml-2 inline-flex items-center gap-1 text-xs ${tone}`}>
                      <Icon size={12} aria-hidden="true" /> {text}
                    </span>
                  </td>
                  <td className="py-3">{profile.independent?.[key] ?? 'Not checked'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-3 text-xs leading-5 text-slate-500">
        Recalculated values come from the cited-by counts of the papers below. OpenAlex and Crossref
        cover fewer sources than Google Scholar, so their totals are usually lower.
      </p>
    </section>
  )
}

function YearChart({ data }) {
  const [active, setActive] = useState(null)
  if (!data.length) return null
  const max = Math.max(...data.map((d) => d.citations), 1)
  const peak = data.findIndex((d) => d.citations === max)
  const shown = active ?? peak
  return (
    <section className="flex flex-col rounded-xl border border-slate-200 bg-white p-5">
      <h2 className="font-display text-lg font-semibold">Citations per year</h2>
      <p className="mt-1 text-sm text-slate-500" aria-live="polite">
        {data[shown].year}: <strong className="text-slate-900">{data[shown].citations}</strong>
        {active === null && ' (highest year)'}
      </p>
      <div
        className="mt-4 flex h-48 items-end gap-0.5 border-b border-slate-300"
        onMouseLeave={() => setActive(null)}
      >
        {data.map((d, i) => (
          <button
            key={d.year}
            type="button"
            aria-label={`${d.year}: ${d.citations} ${d.citations === 1 ? 'citation' : 'citations'}`}
            onMouseEnter={() => setActive(i)}
            onFocus={() => setActive(i)}
            onBlur={() => setActive(null)}
            className="flex h-full min-w-0 flex-1 cursor-default items-end justify-center"
          >
            <span
              className={`w-full max-w-6 rounded-t ${i === shown ? 'bg-indigo-700' : 'bg-indigo-400'}`}
              style={{ height: `${(d.citations / max) * 100}%` }}
            />
          </button>
        ))}
      </div>
      <div className="mt-1.5 flex justify-between text-xs text-slate-500">
        <span>{data[0].year}</span>
        <span>{data[data.length - 1].year}</span>
      </div>
    </section>
  )
}

function Papers({ profile }) {
  const [open, setOpen] = useState('')
  const [citing, setCiting] = useState({})

  const toggle = async (paper) => {
    const id = paper.article_id
    if (open === id) return setOpen('')
    setOpen(id)
    if (citing[id]?.results) return
    try {
      const data = await getCitingPapers(paper.verification.openalex_id)
      setCiting((c) => ({ ...c, [id]: data }))
    } catch (err) {
      setCiting((c) => ({ ...c, [id]: { error: err } }))
    }
  }

  return (
    <section className="rounded-xl border border-slate-200 bg-white">
      <div className="px-5 pt-5">
        <h2 className="font-display text-lg font-semibold">Papers</h2>
        <p className="mt-1 text-sm text-slate-500">
          {profile.papers.length} listed on Google Scholar
          {profile.unique_papers < profile.papers.length &&
            `, ${profile.papers.length - profile.unique_papers} of them repeated`}
          . {profile.papers_in_project} in your collection.
          {!profile.complete && ' Google Scholar only shares the 100 most cited papers with apps.'}
        </p>
      </div>
      <div className="relative mt-3 overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead className="border-b border-slate-200 text-xs text-slate-500">
            <tr>
              <th className="px-5 py-2 font-medium">Paper</th>
              <th className="px-3 py-2 font-medium">Year</th>
              <th className="px-3 py-2 text-right font-medium">Cited by</th>
              <th className="px-3 py-2 text-right font-medium">OpenAlex</th>
              <th className="px-3 py-2 text-right font-medium">Crossref</th>
              <th className="px-3 py-2 font-medium">Check</th>
              <th className="px-5 py-2"><span className="sr-only">Citing papers</span></th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {profile.papers.map((paper) => {
              const record = paper.verification
              const isOpen = open === paper.article_id
              return (
                <Fragment key={paper.article_id}>
                  <tr className="align-top">
                    <td className="max-w-md px-5 py-3">
                      {paper.paper_id ? (
                        <Link to={`/papers/${paper.paper_id}`} className="font-medium text-indigo-800 hover:underline">
                          {paper.title}
                        </Link>
                      ) : (
                        <span className="font-medium text-slate-900">{paper.title}</span>
                      )}
                      <p className="mt-0.5 text-xs text-slate-500">
                        {paper.authors.join(', ')}
                        {paper.authors_truncated && ' and others'}
                      </p>
                      {paper.venue && <p className="text-xs text-slate-500">{paper.venue}</p>}
                      {paper.duplicate_of && (
                        <p className="mt-1 text-xs text-amber-700">Repeats another entry on this profile</p>
                      )}
                      {!paper.owner_listed && (
                        <p className="mt-1 text-xs text-amber-700">
                          The profile owner isn&apos;t among the listed authors
                        </p>
                      )}
                    </td>
                    <td className="px-3 py-3 tabular-nums">{paper.year ?? ''}</td>
                    <td className="px-3 py-3 text-right font-semibold tabular-nums">
                      {paper.cited_by_url ? (
                        <a href={paper.cited_by_url} target="_blank" rel="noreferrer" className="hover:underline">
                          {paper.cited_by}
                        </a>
                      ) : (
                        paper.cited_by
                      )}
                    </td>
                    <td className="px-3 py-3 text-right tabular-nums">{record?.openalex_count ?? ''}</td>
                    <td className="px-3 py-3 text-right tabular-nums">{record?.crossref_count ?? ''}</td>
                    <td className="px-3 py-3"><CitationStatus status={paper.status} /></td>
                    <td className="px-5 py-3 text-right">
                      {record?.openalex_count > 0 && (
                        <button
                          type="button"
                          onClick={() => void toggle(paper)}
                          aria-expanded={isOpen}
                          className="inline-flex items-center gap-1 whitespace-nowrap text-xs font-semibold text-indigo-700 hover:underline"
                        >
                          Who cites it
                          <ChevronDown size={13} className={isOpen ? 'rotate-180' : ''} />
                        </button>
                      )}
                    </td>
                  </tr>
                  {isOpen && (
                    <tr>
                      <td colSpan={7} className="bg-slate-50 px-5 py-4">
                        {citing[paper.article_id]?.error ? (
                          <ErrorState error={citing[paper.article_id].error} />
                        ) : citing[paper.article_id] ? (
                          <CitingPapers data={citing[paper.article_id]} />
                        ) : (
                          <p className="text-sm text-slate-500">Loading citing papers...</p>
                        )}
                      </td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
