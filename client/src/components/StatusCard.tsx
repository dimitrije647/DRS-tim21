import type { ConnectionState, ServiceStatus } from '../types/status'

const STATE_LABELS: Record<ConnectionState, string> = {
  checking: 'Checking',
  online: 'Online',
  degraded: 'Degraded',
  offline: 'Offline',
}

interface StatusCardProps {
  name: string
  description: string
  status: ServiceStatus
}

export function StatusCard({ name, description, status }: StatusCardProps) {
  return (
    <article className={`status-card status-card--${status.state}`} aria-live="polite">
      <header className="status-card__header">
        <h2 className="status-card__name">{name}</h2>
        <span className={`status-badge status-badge--${status.state}`}>
          <span className="status-badge__dot" aria-hidden="true" />
          {STATE_LABELS[status.state]}
        </span>
      </header>
      <p className="status-card__description">{description}</p>
      <p className="status-card__detail">{status.detail}</p>
      {status.checkedAt && (
        <p className="status-card__time">
          Last check{' '}
          <time dateTime={status.checkedAt}>{new Date(status.checkedAt).toLocaleTimeString()}</time>
        </p>
      )}
    </article>
  )
}
