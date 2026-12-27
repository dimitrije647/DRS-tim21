/** Users, roles and author verification (owner: Luka). Mirrors engine/app/models/enums.py. */

import type { RecordCatch } from './catch'

export const USER_ROLES = ['ANGLER', 'AUTHOR', 'ADMIN'] as const
export type UserRole = (typeof USER_ROLES)[number]

export const GENDERS = ['MALE', 'FEMALE', 'OTHER'] as const
export type Gender = (typeof GENDERS)[number]

/** Safe for anyone: author cards, comment authors, public profiles. */
export interface PublicUser {
  id: number
  first_name: string
  last_name: string
  role: UserRole
  profile_image_url: string | null
}

/** Full profile: returned only to the user themself and to administrators. */
export interface User extends PublicUser {
  email: string
  /** YYYY-MM-DD */
  date_of_birth: string
  gender: Gender
  country: string
  street: string
  street_number: string
  created_at: string
  updated_at: string
}

/** Public author profile (owner: Milos). */
export interface AuthorProfile extends PublicUser {
  role: 'AUTHOR' | 'ADMIN'
  created_at: string
  location_count: number
  average_rating: number | null
  rating_count: number
  largest_catch: RecordCatch | null
}

export const VERIFICATION_STATUSES = ['PENDING', 'APPROVED', 'REJECTED'] as const
export type VerificationStatus = (typeof VERIFICATION_STATUSES)[number]

/** An angler's request to become an AUTHOR. */
export interface AuthorVerificationRequest {
  id: number
  user: PublicUser
  status: VerificationStatus
  motivation: string
  admin_comment: string | null
  reviewed_by_id: number | null
  reviewed_at: string | null
  created_at: string
  updated_at: string
}

export interface LoginRequest {
  email: string
  password: string
}

export interface RegisterRequest {
  first_name: string
  last_name: string
  email: string
  password: string
  date_of_birth: string
  gender: Gender
  country: string
  street: string
  street_number: string
}

export interface LoginResponse {
  access_token: string
  token_type: 'Bearer'
  /** Seconds until the access token expires. */
  expires_in: number
  user: User
}
