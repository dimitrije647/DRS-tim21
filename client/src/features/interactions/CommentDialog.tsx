import { useLayoutEffect, useRef, useState, type FormEvent } from 'react'
import { ApiRequestError } from '../../services/apiClient'
import { tokenStore } from '../../services/authToken'
import type { Comment } from '../../types/location'
import { createComment, deleteComment, updateComment } from './api'
import { normalize, validate, writeError, type Draft, type Issues } from './commentForm'
import { invalidateComments } from './useComments'

export type Action = { kind: 'create'; comment?: never } | { kind: 'edit' | 'delete'; comment: Comment }

interface Props {
  locationId: number
  action: Action
  isCurrent: () => boolean
  onClose: (notice?: string) => void
}

export function CommentDialog({ locationId, action, isCurrent, onClose }: Props) {
  const { kind, comment } = action
  const dialog = useRef<HTMLDialogElement>(null)
  const submitting = useRef(false)
  const focusError = useRef(false)
  const [pending, setPending] = useState(false)
  const [blocked, setBlocked] = useState(false)
  const [issues, setIssues] = useState<Issues>({})
  const [draft, setDraft] = useState<Draft>({
    title: comment?.title ?? '', content: comment?.content ?? '', image_url: comment?.image_url ?? '',
  })
  const deleting = kind === 'delete'
  const count = [...normalize(draft.content)].length
  const label = deleting ? 'Delete' : comment ? 'Save changes' : 'Post comment'

  useLayoutEffect(() => {
    const node = dialog.current!
    node.showModal()
    return () => node.close()
  }, [])

  useLayoutEffect(() => {
    if (deleting && pending) dialog.current?.querySelector('h2')?.focus()
  }, [deleting, pending])

  useLayoutEffect(() => {
    if (focusError.current) {
      focusError.current = false
      dialog.current?.querySelector<HTMLElement>('[aria-invalid="true"]:enabled, [role="alert"]')?.focus()
    }
  }, [issues])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (submitting.current || blocked || !isCurrent()) return
    const checked = validate(draft, comment)
    if (!deleting && Object.keys(checked.issues).length) {
      focusError.current = true
      setIssues(checked.issues)
      return
    }
    if (kind === 'edit' && !Object.keys(checked.changes).length) {
      onClose()
      return
    }
    submitting.current = true
    setPending(true)
    setIssues({})
    const current = () => dialog.current?.open && isCurrent()
    const submittedToken = tokenStore.getToken()
    try {
      if (kind === 'delete') await deleteComment(comment.id)
      else if (kind === 'edit') await updateComment(comment.id, checked.changes)
      else await createComment(locationId, checked.input)
    } catch (error) {
      const status = error instanceof ApiRequestError ? error.status : null
      // The request can outlive this dialog. Never clear a newer login, even for the same user.
      if (status === 401) {
        if (submittedToken && tokenStore.getToken() === submittedToken) tokenStore.setToken(null)
        return
      }
      // A lost response does not tell us whether the server committed.
      if (!status || status >= 500 || status === 404 || status === 409) invalidateComments(locationId)
      if (!current()) return
      submitting.current = false
      setPending(false)
      setBlocked(status === 403 || status === 404)
      focusError.current = true
      setIssues(writeError(error, kind === 'create'))
      return
    }
    const active = current()
    invalidateComments(locationId, Boolean(active && kind === 'create'))
    if (active) onClose(deleting ? 'Comment deleted.' : comment ? 'Comment updated.' : 'Comment posted.')
  }

  function field(name: keyof Draft) {
    return {
      id: 'comment-' + name, name, value: draft[name],
      'aria-invalid': Boolean(issues[name]),
      'aria-describedby': 'comment-' + name + '-hint',
      onChange: (event: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement>) => {
        setDraft({ ...draft, [name]: event.target.value })
        setIssues(previous => ({ ...previous, [name]: undefined }))
      },
    }
  }

  return (
    <dialog ref={dialog} className="location-confirm comment-dialog" aria-labelledby="comment-action"
      aria-describedby={deleting ? 'comment-warning' : undefined}
      onCancel={event => {
        event.preventDefault()
        if (!submitting.current) onClose()
      }}>
      <h2 id="comment-action" tabIndex={deleting && pending ? -1 : undefined}>
        {deleting ? 'Delete comment?' : comment ? 'Edit comment' : 'Write a comment'}
      </h2>
      <form noValidate onSubmit={submit} aria-busy={pending}>
        {deleting ? (
          <p id="comment-warning">Permanently delete <strong>{comment.title}</strong>? This cannot be undone.</p>
        ) : (
          <fieldset disabled={pending || blocked}>
            <label htmlFor="comment-title">Title</label>
            <textarea {...field('title')} rows={1} required />
            <span id="comment-title-hint">{issues.title}</span>
            <label htmlFor="comment-content">Content</label>
            <textarea {...field('content')} rows={5} required />
            <span id="comment-content-hint">{issues.content}
              <small>{count} / 2000</small>
            </span>
            <label htmlFor="comment-image_url">Catch image URL (optional)</label>
            <textarea {...field('image_url')} rows={1} inputMode="url" placeholder="https://…" />
            <span id="comment-image_url-hint">{issues.image_url}</span>
          </fieldset>
        )}
        {issues.summary && <p role="alert" tabIndex={-1}>{issues.summary}</p>}
        <div className="location-management">
          <button type="button" className="location-button" disabled={pending}
            onClick={() => onClose()}>{blocked ? 'Close' : 'Cancel'}</button>
          {!blocked && <button type="submit" disabled={pending}
            className={'location-button location-button--' + (deleting ? 'danger' : 'primary')}>
            {pending ? 'Working…' : label}
          </button>}
        </div>
      </form>
    </dialog>
  )
}
