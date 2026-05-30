import { apiRequest } from './api'
import type { CurrentUser } from '../types/auth'

export function getCurrentUser(): Promise<CurrentUser> {
  return apiRequest<CurrentUser>('/api/auth/me')
}
