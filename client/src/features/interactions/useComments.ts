import { useEffect, useRef, useState } from 'react'
import type { PaginatedResponse, PaginationMeta } from '../../types/api'
import type { Comment } from '../../types/location'
import { getComments } from './api'

// A completed write can outlive both the session and the original details page.
const changes = new EventTarget()

export function invalidateComments(id: number, firstPage = false) {
  changes.dispatchEvent(new CustomEvent(String(id), { detail: firstPage }))
}

export function useComments(id: number) {
  const heading = useRef<HTMLHeadingElement>(null)
  const navigation = useRef<HTMLElement>(null)
  const read = useRef<AbortController | null>(null)
  const [query, setQuery] = useState({ page: 1 })
  const [meta, setMeta] = useState<PaginationMeta>()
  const [response, setResponse] = useState<{
    result?: PaginatedResponse<Comment>
    error?: Error
  }>()

  useEffect(() => {
    function refresh(event: Event) {
      read.current?.abort()
      setResponse(undefined)
      setQuery(previous => ({ page: (event as CustomEvent<boolean>).detail ? 1 : previous.page }))
    }
    changes.addEventListener(String(id), refresh)
    return () => changes.removeEventListener(String(id), refresh)
  }, [id])

  useEffect(() => {
    const controller = new AbortController()
    read.current = controller
    getComments(id, query.page, controller.signal).then(result => {
      if (controller.signal.aborted) return
      const last = Math.max(1, result.meta.pages)
      if (last === 1 && navigation.current?.contains(document.activeElement)) heading.current?.focus()
      setMeta(result.meta)
      if (query.page > last) {
        setQuery({ page: last })
        return
      }
      setResponse({ result })
    }).catch(error => {
      if (!controller.signal.aborted) setResponse({ error })
    })
    return () => controller.abort()
  }, [id, query])

  function load(page: number) {
    if (!response || read.current?.signal.aborted) return
    if (response.error) heading.current?.focus()
    read.current?.abort()
    setResponse(undefined)
    setQuery({ page })
  }

  return { page: query.page, meta, heading, navigation, load,
    result: response?.result, error: response?.error }
}
