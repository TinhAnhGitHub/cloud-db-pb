import { useCallback, useEffect, useState, useRef } from 'react'
import { Link } from 'react-router-dom'

import { useFilesStore } from '../stores/filesStore'
import { isFileReady } from '../types/file'
import { toastSuccess, toastError, toastInfo, useToastStore } from '../stores/toastStore'

const UNDO_GRACE_MS = 4000

export function FilesPage() {
  const files = useFilesStore((s) => s.files)
  const total = useFilesStore((s) => s.total)
  const page = useFilesStore((s) => s.page)
  const pages = useFilesStore((s) => s.pages)
  const isLoading = useFilesStore((s) => s.isLoading)
  const error = useFilesStore((s) => s.error)
  const fetchFiles = useFilesStore((s) => s.fetchFiles)
  const deleteFile = useFilesStore((s) => s.deleteFile)
  const search = useFilesStore((s) => s.search)
  const setSearch = useFilesStore((s) => s.setSearch)
  const statusFilter = useFilesStore((s) => s.statusFilter)
  const setStatusFilter = useFilesStore((s) => s.setStatusFilter)
  const toggleFileSelection = useFilesStore((s) => s.toggleFileSelection)
  const selectedFileIds = useFilesStore((s) => s.selectedFileIds)
  const clearFileSelection = useFilesStore((s) => s.clearFileSelection)

  const [searchInput, setSearchInput] = useState(search)
  const [deletingIds, setDeletingIds] = useState<Set<string>>(new Set())
  const pendingDeletesRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map())

  useEffect(() => {
    void fetchFiles({ page: 1, limit: 20, search, status: statusFilter || undefined })
  }, [fetchFiles, search, statusFilter])

  // Cleanup pending timers on unmount
  useEffect(() => {
    return () => {
      pendingDeletesRef.current.forEach((timer) => clearTimeout(timer))
    }
  }, [])

  const handleSearch = useCallback(() => {
    setSearch(searchInput)
  }, [searchInput, setSearch])

  const handleSearchKey = useCallback(
    (e: React.KeyboardEvent) => {
      if (e.key === 'Enter') handleSearch()
    },
    [handleSearch],
  )

  const goToPage = useCallback(
    (p: number) => {
      void fetchFiles({ page: p, limit: 20, search, status: statusFilter || undefined })
    },
    [fetchFiles, search, statusFilter],
  )

  function executeDelete(fileId: string, fileName: string) {
    setDeletingIds((prev) => new Set(prev).add(fileId))

    deleteFile(fileId)
      .then(() => {
        toastSuccess(`Deleted "${fileName}"`)
      })
      .catch(() => {
        toastError(`Failed to delete "${fileName}"`, 'Click to retry')
      })
      .finally(() => {
        setDeletingIds((prev) => {
          const next = new Set(prev)
          next.delete(fileId)
          return next
        })
        pendingDeletesRef.current.delete(fileId)
      })
  }

  function handleDelete(fileId: string, fileName: string) {
    // Mark as pending deletion immediately (dimmed state)
    setDeletingIds((prev) => new Set(prev).add(fileId))

    // Show undo toast
    const toastId = useToastStore.getState().addToast({
      type: 'info',
      title: `Deleting "${fileName}"...`,
      description: 'Click undo to cancel',
      duration: UNDO_GRACE_MS,
      action: {
        label: 'Undo',
        onClick: () => {
          // Cancel the pending deletion
          const timer = pendingDeletesRef.current.get(fileId)
          if (timer) {
            clearTimeout(timer)
            pendingDeletesRef.current.delete(fileId)
          }
          setDeletingIds((prev) => {
            const next = new Set(prev)
            next.delete(fileId)
            return next
          })
          useToastStore.getState().removeToast(toastId)
          toastInfo(`Cancelled deletion of "${fileName}"`)
        },
      },
    })

    // Schedule actual deletion after grace period
    const timer = setTimeout(() => {
      executeDelete(fileId, fileName)
    }, UNDO_GRACE_MS)
    pendingDeletesRef.current.set(fileId, timer)
  }

  function handleBatchDelete() {
    if (selectedFileIds.length === 0) return
    const count = selectedFileIds.length
    if (!window.confirm(`Delete ${count} file${count > 1 ? 's' : ''}?`)) return

    for (const id of selectedFileIds) {
      const file = files.find((f) => f.file_id === id)
      if (file) {
        executeDelete(id, file.original_filename)
      }
    }
    clearFileSelection()
    toastInfo(`Deleting ${count} file${count > 1 ? 's' : ''}...`)
  }

  return (
    <section className="page-card">
      <div className="page-header">
        <h2 className="page-title">Files</h2>
        {selectedFileIds.length > 0 && (
          <div className="page-header-actions">
            <span className="selection-count">{selectedFileIds.length} selected</span>
            <button type="button" className="btn-sm btn-danger" onClick={handleBatchDelete}>
              Delete selected
            </button>
            <button type="button" className="btn-sm" onClick={clearFileSelection}>
              Clear
            </button>
          </div>
        )}
      </div>

      <div className="files-toolbar">
        <input
          type="text"
          className="files-search-input"
          placeholder="Search files..."
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          onKeyDown={handleSearchKey}
          onBlur={handleSearch}
        />
        <select
          className="files-filter-select"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="">All statuses</option>
          <option value="processed">Processed</option>
          <option value="ready">Ready</option>
          <option value="processing">Processing</option>
          <option value="uploading">Uploading</option>
          <option value="error">Error</option>
        </select>
      </div>

      {isLoading && <p className="page-description">Loading files...</p>}
      {error && <div className="form-error">{error}</div>}

      {!isLoading && files.length === 0 && (
        <p className="page-description">No files found. Upload a CSV to get started.</p>
      )}

      <div className="files-grid">
        {files.map((file) => {
          const isDeleting = deletingIds.has(file.file_id)
          const isSelected = selectedFileIds.includes(file.file_id)
          return (
            <div
              key={file.file_id}
              className={`file-card ${isDeleting ? 'file-card-deleting' : ''} ${isSelected ? 'file-card-selected' : ''}`}
            >
              <div className="file-card-header">
                <label className="file-card-select">
                  <input
                    type="checkbox"
                    checked={isSelected}
                    onChange={() => toggleFileSelection(file.file_id)}
                    disabled={isDeleting}
                  />
                </label>
                <span className="file-card-name">{file.original_filename}</span>
                <span className={`status-badge status-${file.status ?? 'unknown'}`}>
                  {isDeleting ? 'deleting...' : (file.status ?? 'unknown')}
                </span>
              </div>
              <div className="file-card-meta">
                {file.row_count != null && <span>{file.row_count.toLocaleString()} rows</span>}
                {file.columns.length > 0 && <span>{file.columns.length} columns</span>}
                {file.uploaded_at && <span>{new Date(file.uploaded_at).toLocaleDateString()}</span>}
              </div>
              <div className="file-card-actions">
                {isFileReady(file.status) && !isDeleting && (
                  <>
                    <Link to={`/chat/${file.file_id}`} className="btn-sm">Chat</Link>
                    <Link to={`/data/${file.file_id}`} className="btn-sm">View Data</Link>
                  </>
                )}
                <button
                  type="button"
                  className="btn-sm btn-danger"
                  disabled={isDeleting}
                  onClick={() => handleDelete(file.file_id, file.original_filename)}
                >
                  {isDeleting ? 'Deleting...' : 'Delete'}
                </button>
              </div>
            </div>
          )
        })}
      </div>

      {pages > 1 && (
        <div className="files-pagination">
          <button
            className="btn-sm"
            disabled={page <= 1}
            onClick={() => goToPage(page - 1)}
          >
            Previous
          </button>
          <span className="pagination-info">
            Page {page} of {pages} ({total} files)
          </span>
          <button
            className="btn-sm"
            disabled={page >= pages}
            onClick={() => goToPage(page + 1)}
          >
            Next
          </button>
        </div>
      )}
    </section>
  )
}
