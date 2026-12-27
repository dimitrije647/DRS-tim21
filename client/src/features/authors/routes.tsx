import type { RouteObject } from 'react-router'
import { AuthorProfilePage } from './AuthorProfilePage'

export const routes: RouteObject[] = [
  { path: '/authors/:userId', element: <AuthorProfilePage /> },
]
