import type { RouteObject } from 'react-router'

import { CatchDiaryPage } from './pages/CatchDiaryPage'
import { RecordCatchesPage } from './pages/RecordCatchesPage'
import { LocationCatchesPage } from './pages/LocationCatchesPage'


export const routes: RouteObject[] = [

  {
    path: '/catches',
    element: <CatchDiaryPage />,
  },

  {
    path: '/catches/records',
    element: <RecordCatchesPage />,
  },

  {
    path: '/catches/locations',
    element: <LocationCatchesPage />,
  },

  {
    path: '/catches/locations/:locationId',
    element: <LocationCatchesPage />,
  },

]