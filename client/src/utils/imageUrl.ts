// Match Python str.strip(), including the four ASCII information separators.
export function stripWhitespace(value: string) {
  const space = (char: string) => /\p{White_Space}/u.test(char) || (char >= '\u001c' && char <= '\u001f')
  let start = 0
  let end = value.length
  while (start < end && space(value[start])) start++
  while (end > start && space(value[end - 1])) end--
  return value.slice(start, end)
}

function validReference(value: string) {
  if (/[\p{White_Space}\p{Cc}\p{Cs}\\<>"{}|^\x60]|%(?![\da-f]{2})/iu.test(value)) return false
  // Inspect the authority before URL can silently repair missing slashes, ports or numeric hosts.
  const authority = /^https?:\/\/([^/?#]+)/i.exec(value)?.[1]
  if (!authority || authority.includes('@')) return false
  const match = /^(\[[\da-f:.]+\]|[^:[\]]+)(?::(\d+))?$/i.exec(authority)
  if (!match) return false
  const [, host, port] = match
  if (port !== undefined && (Number(port) < 1 || Number(port) > 65535)) return false
  try {
    if (host.startsWith('[')) return URL.canParse(value)
    const decoded = decodeURIComponent(host).replace(/[。．｡]/gu, '.').replace(/\.$/, '')
    if (/[\u200c\u200d]|(?:^|\.)\p{M}/u.test(decoded)) return false
    // Use the browser's ASCII hostname for DNS limits, never for the submitted value.
    const ascii = new URL(value).hostname.replace(/\.$/, '')
    if (/^\d+\.\d+\.\d+\.\d+$/.test(ascii)) return decoded === ascii
    return ascii.length <= 253 && ascii.split('.').every(label =>
      /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/i.test(label))
  } catch {
    return false
  }
}

export function validateImageUrl(raw: string, original?: string | null) {
  // Legacy references may contain surrounding whitespace or fail today's syntax checks.
  if (raw === original) return { value: original }
  const value = stripWhitespace(raw) || null
  if (value && [...value].length > 500) return { value, error: 'Use at most 500 characters.' }
  if (value && !validReference(value)) return { value, error: 'Enter a valid HTTP or HTTPS image URL.' }
  return { value }
}
