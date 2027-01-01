import { useQuery } from '@tanstack/react-query'
import { NavLink, Route, Routes } from 'react-router-dom'
import { getHealth } from './api'
import DashboardPage from './DashboardPage'
import HomePage from './HomePage'
import ReviewPage from './ReviewPage'

function navClass({ isActive }: { isActive: boolean }) {
  return `rounded px-3 py-1 ${isActive ? 'bg-blue-600 text-white' : 'border'}`
}

function BackendStatus() {
  const health = useQuery({ queryKey: ['health'], queryFn: getHealth })
  if (health.isPending) return <span className="text-sm">Checking backend…</span>
  if (health.isError || health.data.status !== 'ok') {
    return <span className="text-sm text-red-600">❌ Backend is not reachable</span>
  }
  return <span className="text-sm text-green-700">✅ Backend connected</span>
}

function NotFound() {
  return <p>Page not found.</p>
}

function App() {
  return (
    <main className="mx-auto max-w-6xl p-6">
      <header className="mb-6 flex flex-wrap items-center gap-3">
        <h1 className="mr-4 text-2xl font-bold">BelegPilot</h1>
        <nav className="flex gap-2">
          <NavLink to="/" end className={navClass}>
            Invoices
          </NavLink>
          <NavLink to="/dashboard" className={navClass}>
            Dashboard
          </NavLink>
        </nav>
        <span className="ml-auto">
          <BackendStatus />
        </span>
      </header>

      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/invoices/:id" element={<ReviewPage />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="*" element={<NotFound />} />
      </Routes>
    </main>
  )
}

export default App
