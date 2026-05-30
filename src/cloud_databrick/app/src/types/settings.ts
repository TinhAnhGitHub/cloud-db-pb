export interface SettingsResponse {
  user_id: string
  display_name: string
  email: string
  avatar_url?: string | null
  updated_at?: string | null
}

export interface SettingsUpdateRequest {
  display_name?: string
  email?: string
  avatar_url?: string
}
