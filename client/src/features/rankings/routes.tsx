import type { RouteObject } from 'react-router'
import { RankingsPage } from './RankingsPage'

export const routes: RouteObject[] = [
  { path: '/rankings', element: <RankingsPage /> },
]
