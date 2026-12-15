interface LoadingStateProps {
  /** Shown next to the spinner and announced to screen readers. */
  label?: string
}

export function LoadingState({ label = 'Loading…' }: LoadingStateProps) {
  return (
    <div className="state state--loading" role="status" aria-live="polite">
      <span className="state__spinner" aria-hidden="true" />
      <p className="state__text">{label}</p>
    </div>
  )
}
