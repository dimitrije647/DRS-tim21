import { Link } from 'react-router'
import { EmptyState } from '../components/EmptyState'

export function NotFoundPage() {
  return (
    <main className="page page--centered">
      <EmptyState
        title="Page not found"
        description="The page you are looking for does not exist."
        action={
          <Link className="summary__button" to="/">
            Back to system status
          </Link>
        }
      />
    </main>
  )
}
