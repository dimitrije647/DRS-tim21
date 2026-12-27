import { Link, useMatch } from 'react-router'
import type { PublicUser } from '../../types/user'
import './authors.css'

export function AuthorLink({ author }: { author: PublicUser }) {
  const profile = useMatch('/authors/:userId')
  const name = `${author.first_name} ${author.last_name}`.trim() || 'Unknown author'
  if ((author.role !== 'AUTHOR' && author.role !== 'ADMIN') || Number(profile?.params.userId) === author.id) {
    return <>{name}</>
  }
  return <Link className="author-link" to={`/authors/${author.id}`}>{name}</Link>
}
