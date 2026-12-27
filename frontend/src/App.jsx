import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { UserProvider } from './context/AppUserContext'
import MainLayout from './layouts/MainLayout'
import Dashboard from './pages/Dashboard'
import Search from './pages/Search'
import IngestSync from './pages/IngestSync'
import PaperDetails from './pages/PaperDetails'
import ResearchAssistant from './pages/ResearchAssistant'
import Recommendations from './pages/Recommendations'
import Bookmarks from './pages/Bookmarks'
import ReadingHistory from './pages/ReadingHistory'
import Authors from './pages/Authors'
import Topics from './pages/Topics'
import ScholarProfiles from './pages/ScholarProfiles'

const GraphExplorer = lazy(() => import('./pages/GraphExplorer'))

export default function App() {
  return (
    <UserProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<MainLayout />}>
            <Route index element={<Dashboard />} />
            <Route path="search" element={<Search />} />
            <Route path="ingest" element={<IngestSync />} />
            <Route path="papers/:paperId" element={<PaperDetails />} />
            <Route
              path="graph"
              element={
                <Suspense
                  fallback={
                    <div className="rounded-xl border border-slate-200 bg-white px-6 py-10 text-center text-sm text-slate-500">
                      Loading graph explorer...
                    </div>
                  }
                >
                  <GraphExplorer />
                </Suspense>
              }
            />
            <Route path="assistant" element={<ResearchAssistant />} />
            <Route path="recommendations" element={<Recommendations />} />
            <Route path="bookmarks" element={<Bookmarks />} />
            <Route path="history" element={<ReadingHistory />} />
            <Route path="authors" element={<Authors />} />
            <Route path="topics" element={<Topics />} />
            <Route path="scholar" element={<ScholarProfiles />} />
            <Route path="scholar/:scholarId" element={<ScholarProfiles />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </UserProvider>
  )
}
