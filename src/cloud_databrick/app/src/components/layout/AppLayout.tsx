import { useEffect } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import {
  Upload,
  FolderOpen,
  MessageSquare,
  Table2,
  Settings,
} from 'lucide-react'

import { useAuthStore } from '../../stores/authStore'
import { ToastContainer } from '../ui/ToastContainer'

const navItems = [
  { to: '/upload', label: 'Upload', icon: Upload },
  { to: '/files', label: 'Files', icon: FolderOpen },
  { to: '/chat', label: 'Chat', icon: MessageSquare },
  { to: '/data', label: 'Data', icon: Table2 },
  { to: '/settings', label: 'Settings', icon: Settings },
]

export function AppLayout() {
  const user = useAuthStore((state) => state.user)
  const isLoading = useAuthStore((state) => state.isLoading)
  const isBootstrapped = useAuthStore((state) => state.isBootstrapped)
  const error = useAuthStore((state) => state.error)
  const bootstrap = useAuthStore((state) => state.bootstrap)

  useEffect(() => {
    void bootstrap()
  }, [bootstrap])

  return (
    <div className="app-shell">
      <aside className="app-sidebar">
        <div className="brand-block">
          <p className="eyebrow">Data Analyst Agent</p>
          <h1 className="brand-title">Cloud Databrick</h1>
        </div>

        <nav className="main-nav" aria-label="Primary">
          {navItems.map((item) => {
            const Icon = item.icon
            return (
              <NavLink
                key={item.to}
                className={({ isActive }) =>
                  isActive ? 'nav-link nav-link-active' : 'nav-link'
                }
                to={item.to}
              >
                <Icon size={18} />
                <span>{item.label}</span>
              </NavLink>
            )
          })}
        </nav>

        <div className="profile-block" aria-live="polite">
          {isLoading && <p className="profile-title">Loading profile...</p>}
          {!isLoading && user && (
            <>
              <p className="profile-title">{user.display_name}</p>
              <p className="profile-meta">{user.email}</p>
            </>
          )}
          {!isLoading && !user && isBootstrapped && (
            <>
              <p className="profile-title">Guest session</p>
              <p className="profile-meta">{error ?? 'User profile unavailable'}</p>
            </>
          )}
        </div>
      </aside>

      <div className="app-content">
        <main className="page-content">
          <Outlet />
        </main>
      </div>
      <ToastContainer />
    </div>
  )
}
