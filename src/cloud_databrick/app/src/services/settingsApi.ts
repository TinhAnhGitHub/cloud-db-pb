import { apiRequest } from './api'
import type { SettingsResponse, SettingsUpdateRequest } from '../types/settings'

export function fetchSettings(): Promise<SettingsResponse> {
  return apiRequest<SettingsResponse>('/api/settings')
}

export function updateSettings(body: SettingsUpdateRequest): Promise<SettingsResponse> {
  return apiRequest<SettingsResponse>('/api/settings', {
    method: 'PUT',
    body: JSON.stringify(body),
  })
}
