import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import {
  BarChart3,
  Bookmark,
  Bot,
  Compass,
  GitBranch,
  History,
  Menu,
  PlusCircle,
  Search,
  Sparkles,
  Tags,
  Users,
  X,
} from 'lucide-react'
import useUser from '../hooks/useUser'

const links = [
  { to: '/', label: 'Dashboard', icon: BarChart3 },
  { to: '/search', label: 'Discover Papers', icon: Compass },
  { to: '/ingest', label: 'Ingest & Sync', icon: PlusCircle },
  { to: '/graph', label: 'Knowledge Graph', icon: GitBranch },
  { to: '/assistant', label: 'AI Assistant', icon: Bot },
  { to: '/recommendations', label: 'Recommendations', icon: Sparkles },
  { to: '/bookmarks', label: 'Bookmarks', icon: Bookmark },
  { to: '/history', label: 'Reading History', icon: History },
  { to: '/authors', label: 'Authors', icon: Users },
  { to: '/topics', label: 'Topics', icon: Tags },
]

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
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 transform border-r border-slate-200 bg-white transition lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-16 items-center justify-between px-5">
          <NavLink to="/" className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-600 text-sm font-bold text-white">
              RG
            </span>
            <span className="font-semibold tracking-tight">ResearchGraph</span>
          </NavLink>
          <button
            type="button"
            className="lg:hidden"
            onClick={() => setOpen(false)}
            aria-label="Close menu"
          >
            <X size={20} />
          </button>
        </div>

        <nav className="space-y-1 px-3 py-4">
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === '/'}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  isActive
                    ? 'bg-indigo-50 text-indigo-700'
                    : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
                }`
              }
            >
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
        </nav>

        <div className="border-t border-slate-200 p-4 sm:hidden">
          <label className="mb-1 block text-xs font-medium text-slate-500">
            MongoDB User ID
          </label>
          <input
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            placeholder="Paste User ID..."
            className="h-9 w-full rounded-lg border border-slate-200 px-3 text-xs outline-none focus:border-indigo-400"
          />
        </div>
      </aside>

      {open && (
        <button
          type="button"
          className="fixed inset-0 z-30 bg-slate-900/20 lg:hidden"
          onClick={() => setOpen(false)}
          aria-label="Close menu overlay"
        />
      )}

      <div className="lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center gap-3 border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <button
            type="button"
            className="lg:hidden"
            onClick={() => setOpen(true)}
            aria-label="Open menu"
          >
            <Menu size={21} />
          </button>
          <form onSubmit={submitSearch} className="relative max-w-xl flex-1">
            <Search
              className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400"
              size={17}
            />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search research papers..."
              className="h-10 w-full rounded-lg border border-slate-200 bg-slate-50 pl-9 pr-3 text-sm outline-none focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100"
            />
          </form>
          <input
            value={userId}
            onChange={(e) => setUserId(e.target.value)}
            placeholder="User ID"
            className="hidden h-9 w-44 rounded-lg border border-slate-200 px-3 text-xs outline-none focus:border-indigo-400 sm:block"
            title="MongoDB user ID for bookmarks, recommendations, and history"
          />
        </header>

        <main className="mx-auto max-w-7xl p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
