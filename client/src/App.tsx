import { useRoutes, type RouteObject } from 'react-router'
import { NotFoundPage } from './pages/NotFoundPage'
import { StatusPage } from './pages/StatusPage'

/**
 * Feature routes are collected automatically: each `src/features/<name>/routes.tsx`
 * exports `routes: RouteObject[]`. Adding routes never requires editing this file.
 */
const featureModules = import.meta.glob<{ routes?: RouteObject[] }>('./features/*/routes.tsx', {
  eager: true,
})
const featureRoutes = Object.values(featureModules).flatMap((module) => module.routes ?? [])

const appRoutes: RouteObject[] = [
  { path: '/', element: <StatusPage /> },
  ...featureRoutes,
  { path: '*', element: <NotFoundPage /> },
]

export default function App() {
  return useRoutes(appRoutes)
}
