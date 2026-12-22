import type { RouteObject } from 'react-router'

import { LocationsPage } from './pages/LocationsPage'
import { LocationDetailsPage } from './pages/LocationDetailsPage'

export const routes: RouteObject[] = [
  {
    path: '/locations',
    element: <LocationsPage />,
  },
  {
    path: '/locations/:locationId',
    element: <LocationDetailsPage />,
  },
]
