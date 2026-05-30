import { useEffect, useState } from 'react'
import { useParams, useNavigate } from 'react-router-dom'
import { useFilesStore } from '../stores/filesStore'
import { useChatStore } from '../stores/chatStore'
import { useSessionStore } from '../stores/sessionStore'
import { isFileReady } from '../types/file'
import { AgentRuntimeProvider } from '../runtime/AgentRuntimeProvider'
import { Thread } from '../components/assistant-ui/thread'
import { DatasetPicker } from '../components/chat/DatasetPicker'
import { SessionSidebar } from '../components/chat/SessionSidebar'
import { EmptyChatState } from '../components/chat/EmptyChatState'
import {
  ExecuteSqlToolUI,
  GetSchemaToolUI,
  ExecuteCodeToolUI,
  SqlToDataframeToolUI,
} from '../components/tools'
import { Menu, Loader2 } from 'lucide-react'

export function ChatPage() {
  const { fileId, sessionId: routeSessionId } = useParams<{
    fileId?: string
    sessionId?: string
  }>()
  const navigate = useNavigate()

  const files = useFilesStore((s) => s.files)
  const fetchFiles = useFilesStore((s) => s.fetchFiles)
  const selectedFileIds = useChatStore((s) => s.selectedFileIds)
  const addFileId = useChatStore((s) => s.addFileId)

  const activeSessionId = useSessionStore((s) => s.activeSessionId)
  const threadLoading = useSessionStore((s) => s.threadLoading)
  const threadError = useSessionStore((s) => s.threadError)
  const selectSession = useSessionStore((s) => s.selectSession)
  const clearActiveSession = useSessionStore((s) => s.clearActiveSession)

  const [pickerOpen, setPickerOpen] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)

  // Load files on mount
  useEffect(() => {
    void fetchFiles()
  }, [fetchFiles])

  // Auto-select file from route
  useEffect(() => {
    if (fileId && !selectedFileIds.includes(fileId)) {
      addFileId(fileId)
    }
  }, [fileId, selectedFileIds, addFileId])

  // Sync session from URL
  useEffect(() => {
    if (routeSessionId && routeSessionId !== activeSessionId) {
      selectSession(routeSessionId).catch(() => {
        navigate('/chat', { replace: true })
      })
    }
  }, [routeSessionId, selectSession]) // eslint-disable-line react-hooks/exhaustive-deps

  // Sync URL from active session
  useEffect(() => {
    if (activeSessionId && activeSessionId !== routeSessionId) {
      navigate(`/chat/s/${activeSessionId}`, { replace: true })
    }
    if (!activeSessionId && routeSessionId) {
      navigate('/chat', { replace: true })
    }
  }, [activeSessionId, navigate]) // eslint-disable-line react-hooks/exhaustive-deps

  // Clear session on thread error (e.g. session deleted)
  useEffect(() => {
    if (threadError && activeSessionId) {
      clearActiveSession()
      navigate('/chat', { replace: true })
    }
  }, [threadError, activeSessionId, clearActiveSession, navigate])

  const readyFiles = files.filter((f) => isFileReady(f.status))

  return (
    <section className="chat-workspace">
      {/* Sidebar toggle for mobile */}
      <button
        type="button"
        className="sidebar-toggle"
        onClick={() => setSidebarOpen(!sidebarOpen)}
        aria-label="Toggle sidebar"
      >
        <Menu size={20} />
      </button>

      {/* Session sidebar */}
      <div className={`session-sidebar-container ${sidebarOpen ? 'session-sidebar-container-open' : ''}`}>
        <SessionSidebar />
      </div>

      {/* Main chat area */}
      <div className="chat-main-area">
        {/* Top bar: dataset selector */}
        <div className="chat-topbar">
          <button
            type="button"
            className="dataset-trigger"
            onClick={() => setPickerOpen(true)}
          >
            <span className="dataset-trigger-icon">📊</span>
            <span className="dataset-trigger-label">
              {selectedFileIds.length === 0
                ? 'Select Dataset'
                : `${selectedFileIds.length} dataset${selectedFileIds.length > 1 ? 's' : ''}`}
            </span>
          </button>

          {selectedFileIds.length > 0 && (
            <div className="file-tags">
              {selectedFileIds.map((id) => {
                const f = readyFiles.find((file) => file.file_id === id)
                return (
                  <span key={id} className="file-tag">
                    {f?.original_filename ?? id}
                    <button
                      type="button"
                      className="file-tag-remove"
                      onClick={() => useChatStore.getState().removeFileId(id)}
                      aria-label="Remove"
                    >
                      ×
                    </button>
                  </span>
                )
              })}
            </div>
          )}
        </div>

        {/* Chat content */}
        <div className="chat-main">
          {activeSessionId && !threadLoading ? (
            <AgentRuntimeProvider
              key={activeSessionId}
              fileIds={selectedFileIds}
            >
              <Thread />
              <ExecuteSqlToolUI />
              <GetSchemaToolUI />
              <ExecuteCodeToolUI />
              <SqlToDataframeToolUI />
            </AgentRuntimeProvider>
          ) : activeSessionId ? (
            <div className="chat-loading">
              <Loader2 size={32} className="spin" />
              <p>Loading conversation...</p>
            </div>
          ) : (
            <EmptyChatState onOpenPicker={() => setPickerOpen(true)} />
          )}
        </div>
      </div>

      {/* Dataset Picker Modal */}
      <DatasetPicker
        files={readyFiles}
        selectedIds={selectedFileIds}
        onSelect={useChatStore.getState().setSelectedFileIds}
        onClose={() => setPickerOpen(false)}
        isOpen={pickerOpen}
      />
    </section>
  )
}
