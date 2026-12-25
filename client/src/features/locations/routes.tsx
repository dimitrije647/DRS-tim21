import type { RouteObject } from 'react-router'

import { LocationsPage } from './pages/LocationsPage'
import { CreateLocationPage } from './pages/CreateLocationPage'
import { EditLocationPage } from './pages/EditLocationPage'
import { LocationDetailsPage } from './pages/LocationDetailsPage'

export const routes: RouteObject[] = [
  {
    path: '/locations',
    element: <LocationsPage />,
  },
  {
    path: '/locations/create',
    element: <CreateLocationPage />,
  },
  {
    path: '/locations/:locationId/edit',
    element: <EditLocationPage />,
  },
  {
    path: '/locations/:locationId',
    element: <LocationDetailsPage />,
  },
]
