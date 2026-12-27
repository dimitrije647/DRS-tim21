import { ApiRequestError, getErrorMessage, getFieldErrors } from '../../services/apiClient'
import type { Comment, CommentInput, CommentPatch } from '../../types/location'

export type Draft = Record<keyof CommentInput, string>
export type Issues = Partial<Draft> & { summary?: string }

export function isImageUrl(value: string) {
  return URL.canParse(value) && ['http:', 'https:'].includes(new URL(value).protocol)
}

// Python str.strip also removes the four ASCII information separators.
export function normalize(value: string) {
  const space = (char: string) => /\p{White_Space}/u.test(char) || (char >= '\u001c' && char <= '\u001f')
  let start = 0
  let end = value.length
  while (start < end && space(value[start])) start++
  while (end > start && space(value[end - 1])) end--
  return value.slice(start, end)
}

export function validate(draft: Draft, original?: Comment) {
  const title = normalize(draft.title)
  const content = normalize(draft.content)
  const image_url = normalize(draft.image_url) || null
  const input = { title, content, image_url }
  const changes: CommentPatch = {}
  const issues: Issues = {}
  if (!title) issues.title = 'Enter a title.'
  if (!content) issues.content = 'Enter a comment.'
  if ([...content].length > 2000) issues.content = 'Use at most 2,000 characters.'
  if (image_url && [...image_url].length > 500) issues.image_url = 'Use at most 500 characters.'
  else if (image_url && image_url !== original?.image_url && !isImageUrl(image_url)) {
    issues.image_url = 'Enter an HTTP or HTTPS image URL.'
  }
  for (const field of ['title', 'content', 'image_url'] as const) {
    const value = input[field]
    if (value && (value.includes('\0') || /[\uD800-\uDFFF]/u.test(value))) {
      issues[field] = 'Enter valid text without null characters.'
    }
  }
  if (original) {
    if (title !== original.title) changes.title = title
    if (content !== original.content) changes.content = content
    if (image_url !== original.image_url) changes.image_url = image_url
  }
  return { input, changes, issues }
}

export function writeError(error: unknown, creating: boolean): Issues {
  if (error instanceof ApiRequestError) {
    switch (error.status) {
      case 400: {
        const issues: Issues = {}
        const summary: string[] = []
        for (const [key, messages] of Object.entries(getFieldErrors(error))) {
          const message = Array.isArray(messages) ? messages.join(' ') : String(messages)
          if (key === 'title' || key === 'content' || key === 'image_url') issues[key] = message
          else summary.push(message)
        }
        return { ...issues, summary: summary.join(' ') || error.message }
      }
      case 403: return { summary: 'You do not have permission to make this change.' }
      case 404: return { summary: creating ? 'This location no longer exists.' : 'This comment no longer exists.' }
      case 409: return { summary: 'This change conflicts with existing data. Check the latest comments.' }
      case 503: return { summary: 'Service temporarily unavailable. Check the comments before trying again.' }
    }
  }
  return { summary: getErrorMessage(error) + ' Change unconfirmed. Check the comments before trying again.' }
}
