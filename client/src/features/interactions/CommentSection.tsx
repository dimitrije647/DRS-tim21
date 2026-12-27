import { useRef, useState } from 'react'
import { EmptyState } from '../../components/EmptyState'
import { ErrorState } from '../../components/ErrorState'
import { LoadingState } from '../../components/LoadingState'
import type { Comment } from '../../types/location'
import { CommentDialog, type Action } from './CommentDialog'
import { isImageUrl } from './commentForm'
import { useComments } from './useComments'
import type { Access } from './useRatings'
import './comments.css'

interface Props {
  locationId: number
  access: Access
}

export function CommentSection({ locationId, access }: Props) {
  const collection = useComments(locationId)
  return (
    <section className="location-details__section comments" aria-label="Location comments">
      <CommentPanel key={JSON.stringify([locationId, access.userId, access.sessionId])}
        locationId={locationId} access={access} collection={collection} />
    </section>
  )
}

function CommentPanel({ locationId, access, collection }: Props & {
  collection: ReturnType<typeof useComments>
}) {
  const { result, meta, heading, navigation, page, load, error } = collection
  const [action, setAction] = useState<Action>()
  const [notice, setNotice] = useState('')
  const trigger = useRef<HTMLButtonElement | null>(null)
  const canWrite = Boolean(access.userId)
  const previousDisabled = !result || page <= 1
  const nextDisabled = !result || page >= result.meta.pages

  function open(button: HTMLButtonElement, next: Action) {
    if (!access.isCurrent?.()) return
    trigger.current = button
    setNotice('')
    setAction(next)
  }

  function close(message = '') {
    setAction(undefined)
    setNotice(message)
    const button = trigger.current
    requestAnimationFrame(() => {
      if (!access.isCurrent?.()) return
      if (!message && button?.isConnected) button.focus()
      else heading.current?.focus()
    })
  }

  return (
    <>
      <div className="comment-row">
        <h2 ref={heading} tabIndex={-1}>Comments{meta && ` (${meta.total})`}</h2>
        {canWrite && (
          <button className="location-button location-button--primary"
            onClick={e => open(e.currentTarget, { kind: 'create' })}>Write a comment</button>
        )}
      </div>
      {!canWrite && <p>{access.message}. Only signed-in users can post comments.</p>}
      <div role="status">{notice}</div>
      {error ? (
        <ErrorState title={meta ? 'Could not refresh comments' : 'Could not load comments'}
          error={error} onRetry={() => load(page)} />
      ) : !result ? <LoadingState label="Loading comments…" />
        : !result.data.length ? <EmptyState title="No comments yet" description="Be the first to share a fishing tip." />
        : (
          <ul className="comment-list">
            {result.data.map(comment => (
              <li key={comment.id}>
                <CommentCard comment={comment} />
                {canWrite && access.userId === comment.user_id && (
                  <div className="location-management">
                    <button className="location-button" aria-describedby={`comment-title-${comment.id}`}
                      onClick={e => open(e.currentTarget, { kind: 'edit', comment })}>
                      Edit
                    </button>
                    <button className="location-button location-button--danger"
                      aria-describedby={`comment-title-${comment.id}`}
                      onClick={e => open(e.currentTarget, { kind: 'delete', comment })}>Delete</button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      {meta && meta.pages > 1 && (
        <nav className="comment-row" ref={navigation} aria-label="Comment pages">
          <button className="location-button" aria-disabled={previousDisabled}
            onClick={() => !previousDisabled && load(page - 1)}>Previous</button>
          <span aria-live="polite">Page {page} of {meta.pages}</span>
          <button className="location-button" aria-disabled={nextDisabled}
            onClick={() => !nextDisabled && load(page + 1)}>Next</button>
        </nav>
      )}
      {action && access.isCurrent && (
        <CommentDialog locationId={locationId} action={action} isCurrent={access.isCurrent}
          onClose={close} />
      )}
    </>
  )
}

function CommentCard({ comment }: { comment: Comment }) {
  const { user, title, content, image_url, created_at, updated_at } = comment
  const name = `${user.first_name} ${user.last_name}`.trim()
  const created = new Date(created_at)
  // The two creation defaults can differ by a few microseconds.
  const edited = Date.parse(updated_at) - created.getTime() >= 1000
  const initials = [user.first_name, user.last_name].map(part => [...part][0]).join('')
  return (
    <>
      <div className="comment-byline">
        <span className="comment-avatar" aria-hidden="true">
          {user.profile_image_url ? (
            <CommentImage key={user.profile_image_url} src={user.profile_image_url} alt="" fallback={initials} />
          ) : initials}
        </span>
        <strong>{name}</strong>
        <time dateTime={created_at}>{created.toLocaleString()}</time>
        {edited && <span>Edited</span>}
      </div>
      <h3 id={`comment-title-${comment.id}`}>{title}</h3>
      <p>{content}</p>
      {image_url && <CommentImage key={image_url} src={image_url}
        alt={`Catch shared by ${name}`} fallback="Catch image unavailable" />}
    </>
  )
}

function CommentImage({ src, alt, fallback }: { src: string; alt: string; fallback: string }) {
  const [failed, setFailed] = useState(false)
  if (failed || !isImageUrl(src)) return <span>{fallback}</span>
  return <img src={src} alt={alt} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
}
