import { useEffect, useRef, useState } from 'react'
import { ApiRequestError, getErrorMessage } from '../../services/apiClient'
import type { PaginatedResponse } from '../../types/api'
import type { Rating } from '../../types/location'
import type { useLocationAccess } from '../locations/hooks/useLocationAccess'
import { getMyRating, getRatings, removeRating, saveRating } from './api'

export type Access = ReturnType<typeof useLocationAccess>

function mutationError(error: unknown) {
  if (error instanceof ApiRequestError) {
    switch (error.status) {
      case 400: return 'Select a whole number of stars from 1 to 5.'
      case 401: return 'Your session is no longer valid. Sign in again.'
      case 403: return 'You cannot rate this location.'
      case 404: return 'This location is no longer available.'
      case 409: return 'The rating could not be changed. Refresh before trying again.'
    }
  }
  return `${getErrorMessage(error)} The change could not be confirmed. Refresh before trying again.`
}

// The enclosing panel is keyed by location and session.
export function useRatings(id: number, access: Access, owner: boolean,
                           publicVersion: number, refreshPublic: () => void) {
  const [page, setPage] = useState(1)
  const [revision, setRevision] = useState(0)
  const [pages, setPages] = useState(0)
  const [response, setResponse] = useState<{
    version: number
    result?: PaginatedResponse<Rating>
    error?: Error
  }>()
  const currentPage = response?.version === publicVersion ? response : undefined
  const heading = useRef<HTMLHeadingElement>(null)
  const navigation = useRef<HTMLElement>(null)
  // undefined needs a read, null is a confirmed absence.
  const [saved, setSaved] = useState<number | null>()
  const [personalError, setPersonalError] = useState<Error>()
  const [selected, setSelected] = useState<number>()
  const [pending, setPending] = useState(false)
  const [notice, setNotice] = useState('')
  const [failure, setFailure] = useState('')
  const [blocked, setBlocked] = useState(false)
  const writing = useRef(false)
  const mounted = useRef(false)
  const read = useRef<AbortController | null>(null)

  useEffect(() => {
    mounted.current = true
    return () => { mounted.current = false }
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    read.current = controller
    getRatings(id, page, controller.signal).then(result => {
      if (controller.signal.aborted) return
      const last = Math.max(1, result.meta.pages)
      if (page > last || (last === 1 && navigation.current?.contains(document.activeElement))) {
        heading.current?.focus()
      }
      setPages(result.meta.pages)
      if (page > last) {
        setPage(last)
        return
      }
      setResponse({ version: publicVersion, result })
    }).catch(error => {
      if (!controller.signal.aborted) setResponse({ version: publicVersion, error })
    })
    return () => controller.abort()
  }, [id, page, revision, publicVersion])

  // A write supersedes any pending personal read. Its response supplies the new saved score.
  useEffect(() => {
    if (!access.userId || owner || pending || blocked || personalError || saved !== undefined) return
    const controller = new AbortController()
    getMyRating(id, controller.signal).then(rating => {
      if (!controller.signal.aborted) setSaved(rating?.score ?? null)
    }).catch(error => {
      if (controller.signal.aborted) return
      if (error instanceof ApiRequestError && error.status === 401) {
        setBlocked(true)
        setFailure(mutationError(error))
      } else setPersonalError(error)
    })
    return () => controller.abort()
  }, [id, access.userId, owner, pending, blocked, personalError, saved])

  function load(nextPage: number) {
    if (!currentPage || pending) return
    if (currentPage.error) heading.current?.focus()
    read.current?.abort()
    setResponse(undefined)
    setPage(nextPage)
    setRevision(value => value + 1)
  }

  async function change(score: number | null) {
    if (writing.current || blocked || !access.isCurrent?.()) return
    writing.current = true
    setPersonalError(undefined)
    setPending(true)
    setNotice('')
    setFailure('')
    const current = () => mounted.current && access.isCurrent?.()
    try {
      const rating = score === null ? await removeRating(id) : await saveRating(id, score)
      // Public data belongs to the location even if the original session has ended.
      refreshPublic()
      if (!current()) return
      setSaved(rating ? rating.score : null)
      setSelected(undefined)
      setNotice(rating ? 'Rating saved.' : 'Rating removed.')
    } catch (error) {
      if (!current()) return
      const status = error instanceof ApiRequestError ? error.status : null
      if (status === 404 && score === null) {
        setSaved(null)
        setNotice('No personal rating was found to remove.')
        refreshPublic()
      } else {
        setFailure(mutationError(error))
        setBlocked(status === 401 || status === 403 || status === 404)
        if (!status || status >= 500) setSaved(undefined)
      }
    } finally {
      writing.current = false
      if (current()) setPending(false)
    }
  }

  function refresh() {
    setFailure('')
    setSaved(undefined)
    refreshPublic()
  }

  return { page, pages, heading, navigation, load, result: currentPage?.result, loadError: currentPage?.error,
    saved, personalError, retryPersonal: () => setPersonalError(undefined),
    selected, setSelected, pending, notice,
    failure, blocked, change, refresh }
}
