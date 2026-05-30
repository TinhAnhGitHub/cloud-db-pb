import { Navigate, createBrowserRouter } from 'react-router-dom'

import { AppLayout } from './components/layout/AppLayout'
import { ChatPage } from './pages/ChatPage'
import { DataViewerPage } from './pages/DataViewerPage'
import { FilesPage } from './pages/FilesPage'
import { NotFoundPage } from './pages/NotFoundPage'
import { SettingsPage } from './pages/SettingsPage'
import { UploadPage } from './pages/UploadPage'

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      {
        index: true,
        element: <Navigate to="/chat" replace />,
      },
      {
        path: 'upload',
        element: <UploadPage />,
      },
      {
        path: 'files',
        element: <FilesPage />,
      },
      {
        path: 'chat',
        element: <ChatPage />,
      },
      {
        path: 'chat/s/:sessionId',
        element: <ChatPage />,
      },
      {
        path: 'chat/:fileId',
        element: <ChatPage />,
      },
      {
        path: 'data',
        element: <DataViewerPage />,
      },
      {
        path: 'data/:fileId',
        element: <DataViewerPage />,
      },
      {
        path: 'settings',
        element: <SettingsPage />,
      },
      {
        path: '*',
        element: <NotFoundPage />,
      },
    ],
  },
])
