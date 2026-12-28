import { useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useFavorites } from '../interactions/useFavorites'
import { PopularLocations } from './PopularLocations'
import { TopAuthors } from './TopAuthors'
import '../locations/locations.css'
import './rankings.css'

export function RankingsPage() {
  const [refresh, setRefresh] = useState(0)
  const { access, successId } = useFavorites()

  useEffect(() => {
    // A direct fragment visit can precede React mounting the target.
    const popular = document.getElementById('popular-locations')
    const authors = document.getElementById('top-authors')
    if (!popular || !authors) return
    const target = [popular, authors].find(node => '#' + node.id === window.location.hash)
    target?.focus()
    target?.scrollIntoView()
    // Keep a selected heading in view as the preceding cards arrive.
    const observer = new ResizeObserver(() => {
      if (document.activeElement === authors && authors.getBoundingClientRect().top >= innerHeight) {
        authors.scrollIntoView()
      }
    })
    observer.observe(popular.closest('section')!)
    return () => observer.disconnect()
  }, [])

  return (
    <main className="page locations-page rankings-page">
      <nav className="locations-nav" aria-label="Main navigation">
        <Link to="/locations">← Back to fishing locations</Link>
        {access.userId && <Link to="/favorites">My Favorites</Link>}
      </nav>
      <header className="rankings-header">
        <div>
          <p className="page__eyebrow">Fishing community</p>
          <h1 className="page__title">Rankings</h1>
        </div>
        <button type="button" className="location-button" onClick={() => setRefresh(n => n + 1)}>
          Refresh rankings
        </button>
      </header>
      <nav className="locations-nav" aria-label="Ranking sections">
        <a href="#popular-locations">Popular Locations</a>
        <a href="#top-authors">Top Authors</a>
      </nav>
      <PopularLocations refresh={refresh} successId={successId} />
      <TopAuthors refresh={refresh} />
    </main>
  )
}
