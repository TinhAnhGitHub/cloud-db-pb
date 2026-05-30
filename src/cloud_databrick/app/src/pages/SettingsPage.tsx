import { useEffect, useState } from 'react'

import { useAuthStore } from '../stores/authStore'
import { useSettingsStore } from '../stores/settingsStore'
import { toastSuccess, toastError } from '../stores/toastStore'

export function SettingsPage() {
  const user = useAuthStore((state) => state.user)
  const settings = useSettingsStore((s) => s.settings)
  const isLoading = useSettingsStore((s) => s.isLoading)
  const storeError = useSettingsStore((s) => s.error)
  const hydrate = useSettingsStore((s) => s.hydrate)
  const updateSettings = useSettingsStore((s) => s.update)
  const [isSaving, setIsSaving] = useState(false)

  const [displayName, setDisplayName] = useState('')
  const [email, setEmail] = useState('')
  const [avatarUrl, setAvatarUrl] = useState('')

  useEffect(() => {
    void hydrate()
  }, [hydrate])

  useEffect(() => {
    if (settings) {
      setDisplayName(settings.display_name)
      setEmail(settings.email)
      setAvatarUrl(settings.avatar_url ?? '')
    }
  }, [settings])

  async function handleSave(e: React.FormEvent) {
    e.preventDefault()
    setIsSaving(true)
    try {
      await updateSettings({
        display_name: displayName,
        email,
        avatar_url: avatarUrl || undefined,
      })
      toastSuccess('Settings saved')
    } catch (err) {
      toastError('Failed to save settings', err instanceof Error ? err.message : undefined)
    } finally {
      setIsSaving(false)
    }
  }

  if (isLoading && !settings) {
    return (
      <section className="page-card">
        <h2 className="page-title">Settings</h2>
        <p className="page-description">Loading...</p>
      </section>
    )
  }

  return (
    <section className="page-card">
      <h2 className="page-title">Settings</h2>

      <div className="settings-section">
        <h3 className="settings-heading">Account</h3>
        <div className="profile-summary">
          <p><strong>User ID:</strong> {user?.user_id ?? settings?.user_id ?? 'N/A'}</p>
          <p><strong>Name:</strong> {settings?.display_name ?? 'N/A'}</p>
          <p><strong>Email:</strong> {settings?.email ?? 'N/A'}</p>
        </div>
      </div>

      <form className="settings-form" onSubmit={handleSave}>
        <h3 className="settings-heading">Edit Profile</h3>

        {storeError && <div className="form-error">{storeError}</div>}

        <label className="form-label">
          Display Name
          <input
            className="form-input"
            type="text"
            value={displayName}
            onChange={(e) => setDisplayName(e.target.value)}
          />
        </label>

        <label className="form-label">
          Email
          <input
            className="form-input"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>

        <label className="form-label">
          Avatar URL
          <input
            className="form-input"
            type="url"
            value={avatarUrl}
            onChange={(e) => setAvatarUrl(e.target.value)}
            placeholder="https://example.com/avatar.png"
          />
        </label>

        <button className="btn-primary" type="submit" disabled={isSaving}>
          {isSaving ? 'Saving...' : 'Save Settings'}
        </button>
      </form>
    </section>
  )
}
