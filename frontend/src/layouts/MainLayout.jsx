import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Bookmark,
  Bot,
  Compass,
  GitBranch,
  GraduationCap,
  History,
  Menu,
  PlusCircle,
  Search,
  Sparkles,
  Tags,
  UserRound,
  Users,
  X,
} from 'lucide-react'
import useUser from '../hooks/useUser'

const sections = [
  {
    title: 'Explore',
    links: [
      { to: '/', label: 'Dashboard', icon: BarChart3 },
      { to: '/search', label: 'Discover Papers', icon: Compass },
      { to: '/graph', label: 'Knowledge Graph', icon: GitBranch },
      { to: '/assistant', label: 'AI Assistant', icon: Bot },
    ],
  },
  {
    title: 'Library',
    links: [
      { to: '/recommendations', label: 'Recommendations', icon: Sparkles },
      { to: '/bookmarks', label: 'Bookmarks', icon: Bookmark },
      { to: '/history', label: 'Reading History', icon: History },
    ],
  },
  {
    title: 'Catalogue',
    links: [
      { to: '/authors', label: 'Authors', icon: Users },
      { to: '/scholar', label: 'Scholar Profiles', icon: GraduationCap },
      { to: '/topics', label: 'Topics', icon: Tags },
      { to: '/ingest', label: 'Ingest & Sync', icon: PlusCircle },
    ],
  },
]

function BrandMark() {
  return (
    <svg viewBox="0 0 64 64" className="h-9 w-9 shrink-0" aria-hidden="true">
      <rect width="64" height="64" rx="16" fill="#172a29" />
      <g stroke="#72c0b4" strokeWidth="3.2" strokeLinecap="round" fill="none">
        <path d="M20 42 32 22l12 20M20 42h24" />
      </g>
      <circle cx="32" cy="22" r="6" fill="#f2c14e" />
      <circle cx="20" cy="42" r="5.2" fill="#e4eeec" />
      <circle cx="44" cy="42" r="5.2" fill="#42a295" />
    </svg>
  )
}

export default function MainLayout() {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const { userId, setUserId } = useUser()
  const navigate = useNavigate()

  const submitSearch = (event) => {
    event.preventDefault()
    if (query.trim()) {
      navigate(`/search?q=${encodeURIComponent(query.trim())}`)
    }
  }

  return (
    <div className="min-h-screen text-slate-900">
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-64 transform flex-col bg-ink-950 text-ink-300 transition duration-300 lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* faint constellation texture */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 opacity-[0.35]"
          style={{
            backgroundImage:
              'radial-gradient(circle at 20% 15%, rgb(114 192 180 / 0.18), transparent 35%), radial-gradient(circle at 90% 85%, rgb(242 193 78 / 0.10), transparent 40%)',
          }}
        />
        <div className="relative flex h-18 items-center justify-between px-5 pt-1">
          <NavLink to="/" className="flex items-center gap-3">
            <BrandMark />
            <span className="leading-tight">
              <span className="block font-display text-[1.15rem] font-semibold tracking-tight text-white">
                ResearchGraph
              </span>
              <span className="block text-[11px] font-medium uppercase tracking-[0.16em] text-ink-500">
                Paper intelligence
              </span>
            </span>
          </NavLink>
          <button
            type="button"
            className="rounded-md p-1 text-ink-400 hover:text-white lg:hidden"
            onClick={() => setOpen(false)}
            aria-label="Close menu"
          >
            <X size={20} />
          </button>
        </div>

        <nav className="relative flex-1 space-y-6 overflow-y-auto px-3 py-5">
          {sections.map((section) => (
            <div key={section.title}>
              <p className="mb-2 px-3 text-[10.5px] font-semibold uppercase tracking-[0.18em] text-ink-500">
                {section.title}
              </p>
              <div className="space-y-0.5">
                {section.links.map(({ to, label, icon: Icon }) => (
                  <NavLink
                    key={to}
                    to={to}
                    end={to === '/'}
                    onClick={() => setOpen(false)}
                    className={({ isActive }) =>
                      `group relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13.5px] font-medium transition ${
                        isActive
                          ? 'bg-ink-800 text-white'
                          : 'text-ink-300 hover:bg-ink-900 hover:text-white'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <span
                          className={`absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-marker transition-opacity ${
                            isActive ? 'opacity-100' : 'opacity-0'
                          }`}
                        />
                        <Icon
                          size={17}
                          className={isActive ? 'text-marker' : 'text-ink-500 group-hover:text-ink-300'}
                        />
                        {label}
                      </>
                    )}
                  </NavLink>
                ))}
              </div>
            </div>
          ))}
        </nav>

        <div className="relative border-t border-ink-800 p-4 sm:hidden">
          <label className="mb-1.5 block text-[11px] font-semibold uppercase tracking-wider text-ink-500">
            MongoDB User ID
          </label>
          <input
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            placeholder="Paste User ID..."
            className="h-9 w-full rounded-lg border border-ink-700 bg-ink-900 px-3 font-mono text-xs text-ink-100 outline-none placeholder:text-ink-500 focus:border-indigo-400"
          />
        </div>
        <div className="relative hidden border-t border-ink-800 px-5 py-4 text-[11px] leading-relaxed text-ink-500 sm:block">
          MongoDB · Qdrant · Neo4j
          <br />
          Semantic search &amp; knowledge graph
        </div>
      </aside>

      {open && (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-ink-950/40 backdrop-blur-sm lg:hidden"
          onClick={() => setOpen(false)}
          aria-label="Close menu overlay"
        />
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200/80 bg-slate-50/80 px-4 backdrop-blur-md sm:px-6 lg:px-8">
          <button
            type="button"
            className="rounded-md p-1 text-slate-600 hover:text-slate-900 lg:hidden"
            onClick={() => setOpen(true)}
            aria-label="Open menu"
          >
            <Menu size={21} />
          </button>
          <form onSubmit={submitSearch} className="relative max-w-xl flex-1">
            <Search
              className="pointer-events-none absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400"
              size={16}
            />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search research papers..."
              className="h-10 w-full rounded-full border border-slate-200 bg-white pl-10 pr-4 text-sm shadow-[0_1px_2px_rgb(46_42_36/0.04)] outline-none transition placeholder:text-slate-400 focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100"
            />
          </form>
          <label
            className="ml-auto hidden h-9 items-center gap-2 rounded-full border border-slate-200 bg-white pl-3 pr-1 text-slate-500 shadow-[0_1px_2px_rgb(46_42_36/0.04)] focus-within:border-indigo-400 sm:flex"
            title="MongoDB user ID for bookmarks, recommendations, and history"
          >
            <UserRound size={15} />
            <input
              value={userId}
              onChange={(e) => setUserId(e.target.value)}
              placeholder="User ID"
              className="h-7 w-44 bg-transparent font-mono text-xs text-slate-800 outline-none placeholder:font-sans placeholder:text-slate-400"
            />
          </label>
        </header>

        <main className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-10">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
