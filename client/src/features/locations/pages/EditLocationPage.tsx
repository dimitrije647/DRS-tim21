import { Link, useParams } from 'react-router'
import { EmptyState } from '../../../components/EmptyState'
import { LocationEditor } from '../components/LocationEditor'
import { LocationLoader } from '../components/LocationLoader'
import { useLocationAccess } from '../hooks/useLocationAccess'
import { parseLocationId } from '../locationId'
import '../locations.css'

export function EditLocationPage() {
  const id = parseLocationId(useParams().locationId)
  const { sessionId, userId, isCurrent, message } = useLocationAccess()

  return (
    <main className="page locations-page">
      <nav className="locations-nav">
        <Link to={id ? `/locations/${id}` : '/locations'}>← Back to {id ? 'location' : 'locations'}</Link>
      </nav>
      <h1 className="page__title">Edit location</h1>
      {isCurrent ? (
        <LocationLoader key={sessionId} id={id}>
          {location => location.author.id === userId
            ? <LocationEditor key={location.id} location={location} isCurrent={isCurrent} />
            : <EmptyState title="Only the owner can edit this location" />}
        </LocationLoader>
      ) : <EmptyState title={message ?? 'Sign in required'} />}
    </main>
  )
}
