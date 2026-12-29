import { version as reactVersion } from 'react'
import { Link } from 'react-router'
import { useLocationAccess } from '../features/locations/hooks/useLocationAccess'
import '../features/locations/locations.css'
import { StatusCard } from '../components/StatusCard'
import { useHealthChecks } from '../hooks/useHealthChecks'
import { useSocketStatus } from '../hooks/useSocketStatus'
import { env } from '../services/env'
import type { ServiceStatus } from '../types/status'

export function StatusPage() {
  const { userId } = useLocationAccess()
  const { statuses, refresh } = useHealthChecks()
  const socketStatus = useSocketStatus()

  // This page is rendered by the React client, so reaching this point is the client check.
  const clientStatus: ServiceStatus = {
    state: 'online',
    detail: `Rendered by React ${reactVersion} (Vite ${env.mode} mode)`,
  }

  const services = [
    { name: 'React Client', description: 'Vite + React + TypeScript', status: clientStatus },
    { name: 'Flask Engine', description: 'GET /api/health', status: statuses.engine },
    { name: 'PostgreSQL', description: 'GET /api/health/db', status: statuses.database },
    { name: 'Redis', description: 'GET /api/health/redis', status: statuses.redis },
    { name: 'WebSocket', description: 'Socket.IO health:ping', status: socketStatus },
    { name: 'Celery Worker', description: 'GET /api/health/worker', status: statuses.worker },
  ]

  const pending = services.filter((service) => service.status.state === 'checking').length
  const failing = services.filter(
    (service) => service.status.state === 'offline' || service.status.state === 'degraded',
  ).length

  let summary = 'All systems operational'
  let summaryState = 'online'
  if (failing > 0) {
    summary = `${failing} of ${services.length} services need attention`
    summaryState = 'offline'
  } else if (pending > 0) {
    summary = 'Running connection checks…'
    summaryState = 'checking'
  }

  return (
    <main className="page">
      <header className="page__header">
        <p className="page__eyebrow">Distributed Computer Systems 2026/2027</p>
        <h1 className="page__title">DRS Tim 21 — Fishing Platform</h1>
        <p className="page__subtitle">
          A distributed platform for sharing fishing locations, experiences and catches.
        </p>
      </header>

      <nav className="locations-nav" aria-label="Main navigation">
        <Link to="/locations">Locations</Link>
        <Link to="/rankings">Rankings</Link>
        <Link to="/catches/records">Record catches</Link>
        {userId && <Link to="/favorites">My Favorites</Link>}
        {userId && <Link to="/catches">My Catch Diary</Link>}
      </nav>

      <section className="summary" aria-label="System summary">
        <span className={`summary__indicator summary__indicator--${summaryState}`} aria-hidden="true" />
        <p className="summary__text">{summary}</p>
        <button type="button" className="summary__button" onClick={refresh}>
          Re-check
        </button>
      </section>

      <section className="status-grid" aria-label="Service status">
        {services.map((service) => (
          <StatusCard key={service.name} {...service} />
        ))}
      </section>

      <footer className="page__footer">
        Engine: <code>{env.engineUrl}</code> · Socket.IO: <code>{env.socketUrl}</code>
      </footer>
    </main>
  )
}
