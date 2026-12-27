import type { RouteObject } from 'react-router'
import { FavoritesPage } from './FavoritesPage'

export const routes: RouteObject[] = [
  { path: '/favorites', element: <FavoritesPage /> },
]
