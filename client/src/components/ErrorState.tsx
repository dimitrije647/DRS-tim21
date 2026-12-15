import { getErrorMessage } from '../services/apiClient'

interface ErrorStateProps {
  /** Any thrown value; API errors show their server message. */
  error?: unknown
  title?: string
  /** Shows a "Try again" button when provided. */
  onRetry?: () => void
}

export function ErrorState({ error, title = 'Something went wrong', onRetry }: ErrorStateProps) {
  return (
    <div className="state state--error" role="alert">
      <p className="state__title">{title}</p>
      {error !== undefined && <p className="state__text">{getErrorMessage(error)}</p>}
      {onRetry && (
        <button type="button" className="summary__button" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  )
}
