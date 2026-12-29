import { useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { ApiRequestError } from '../../../services/apiClient'
import type { FishingLocation } from '../../../types/location'
import { deleteLocation } from '../api'

function deleteError(error: unknown) {
  const status = error instanceof ApiRequestError ? error.status : null
  switch (status) {
    case 401: return 'Your session is no longer valid. Sign in again.'
    case 403: return 'Only the owner can delete this location.'
    case 404: return 'This location no longer exists.'
    case 409: return 'This location is still referenced or conflicts with other data.'
    case 503: return 'The service is temporarily unavailable. Try again later.'
    case 500: return 'The server encountered an error. Check the locations list before retrying.'
    default: return 'Deletion could not be confirmed. Check the locations list before retrying.'
  }
}

interface Props {
  location: FishingLocation
  isCurrent: () => boolean
}

export function LocationActions({ location, isCurrent }: Props) {
  const navigate = useNavigate()
  const trigger = useRef<HTMLButtonElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const cancel = useRef<HTMLButtonElement>(null)
  const pending = useRef(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState('')

  useLayoutEffect(() => {
    if (deleting) dialog.current?.querySelector('h2')?.focus()
    else if (error) cancel.current?.focus()
  }, [deleting, error])

  async function confirmDelete() {
    if (pending.current || !dialog.current?.open || !isCurrent()) return
    pending.current = true
    setDeleting(true)
    try {
      await deleteLocation(location.id)
      if (dialog.current && isCurrent()) navigate('/locations', { replace: true, state: { locationDeleted: true } })
    } catch (failure) {
      if (!dialog.current || !isCurrent()) return
      pending.current = false
      setDeleting(false)
      setError(deleteError(failure))
    }
  }

  return (
    <div className="location-management">
      <Link className="location-button" to={`/locations/${location.id}/edit`}>Edit location</Link>
      <button ref={trigger} type="button" className="location-button location-button--danger" onClick={() => {
        dialog.current?.showModal()
      }}>Delete location</button>
      <dialog ref={dialog} className="location-confirm" aria-labelledby="delete-title"
        aria-describedby="delete-description" onClose={() => {
          setError('')
          trigger.current?.focus()
        }} onCancel={event => {
          if (pending.current) event.preventDefault()
        }}>
        <h2 id="delete-title" tabIndex={deleting ? -1 : undefined}>Delete location?</h2>
        <p id="delete-description">Deleting <strong>{location.name}</strong> is permanent and cannot be undone.</p>
        {error && <p role="alert">{error}</p>}
        <div className="location-management" aria-live="polite">
          <button ref={cancel} className="location-button" type="button" disabled={deleting}
            onClick={() => dialog.current?.close()}>{error ? 'Close' : 'Cancel'}</button>
          {!error && (
            <button type="button" className="location-button location-button--danger"
              disabled={deleting} onClick={confirmDelete}>
              {deleting ? 'Deleting…' : 'Delete'}
            </button>
          )}
        </div>
      </dialog>
    </div>
  )
}
