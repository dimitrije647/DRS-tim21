import { useState } from 'react'
import type { PublicUser } from '../../types/user'
import './authors.css'

type Identity = Pick<PublicUser, 'first_name' | 'last_name' | 'profile_image_url'>

function Portrait({ author }: { author: Identity }) {
  const [failed, setFailed] = useState(false)
  if (author.profile_image_url && !failed) {
    return <img alt="" src={author.profile_image_url} onError={() => setFailed(true)} />
  }
  const initials = [author.first_name, author.last_name].map(name => Array.from(name.trim())[0]).join('')
  return <>{initials.toUpperCase() || '?'}</>
}

export function AuthorAvatar({ author }: { author: Identity }) {
  return (
    <div className="author-avatar" aria-hidden="true">
      <Portrait key={author.profile_image_url} author={author} />
    </div>
  )
}
