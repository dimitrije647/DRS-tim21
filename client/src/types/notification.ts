/** Real-time notifications delivered over Socket.IO (docs/WEBSOCKET.md). */

import type { FishSpecies, LocationSummary } from './location'
import type { PublicUser, VerificationStatus } from './user'

export interface AuthorRequestCreatedData {
  request_id: number
  user: PublicUser
}

export interface AuthorRequestDecidedData {
  request_id: number
  status: Exclude<VerificationStatus, 'PENDING'>
  admin_comment: string | null
}

export interface CatchRecordedData {
  catch_id: number
  angler: PublicUser
  location: LocationSummary | null
  fish_species: FishSpecies
  weight_kg: number
}

/** Event name → payload `data`. The event name is also the notification `type`. */
export interface NotificationDataMap {
  'author_request:created': AuthorRequestCreatedData
  'author_request:decided': AuthorRequestDecidedData
  'catch:recorded': CatchRecordedData
  'location:catch_recorded': CatchRecordedData
}

export type NotificationType = keyof NotificationDataMap

/** Payload of every notification event. */
export interface Notification<T extends NotificationType = NotificationType> {
  /** UUID, for de-duplication after reconnects. */
  id: string
  type: T
  title: string
  message: string
  created_at: string
  data: NotificationDataMap[T]
}
