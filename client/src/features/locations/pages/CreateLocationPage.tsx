import { Link } from 'react-router'
import { EmptyState } from '../../../components/EmptyState'
import { LocationEditor } from '../components/LocationEditor'
import { useLocationAccess } from '../hooks/useLocationAccess'
import '../locations.css'

export function CreateLocationPage() {
  const access = useLocationAccess()
  return (
    <main className="page locations-page">
      <nav className="locations-nav"><Link to="/locations">← Back to fishing locations</Link></nav>
      <h1 className="page__title">Create location</h1>
      {access.canCreate && access.isCurrent
        ? <LocationEditor key={access.sessionId} isCurrent={access.isCurrent} />
        : <EmptyState title={access.message ?? 'Only authors can create locations'} description="Creating a location requires an active author account." />}
    </main>
  )
}
