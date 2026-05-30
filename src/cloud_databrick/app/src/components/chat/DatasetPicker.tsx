import { useState, useMemo, useRef, useEffect, useCallback } from 'react'
import type { FileInfo } from '../../types/file'

interface DatasetPickerProps {
  files: FileInfo[]
  selectedIds: string[]
  onSelect: (ids: string[]) => void
  onClose: () => void
  isOpen: boolean
}

type SortKey = 'name' | 'rows' | 'columns' | 'date'

function formatDate(iso: string | null): string {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    })
  } catch {
    return '—'
  }
}

export function DatasetPicker({
  files,
  selectedIds,
  onSelect,
  onClose,
  isOpen,
}: DatasetPickerProps) {
  const [search, setSearch] = useState('')
  const [localSelected, setLocalSelected] = useState<Set<string>>(new Set(selectedIds))
  const [focusIdx, setFocusIdx] = useState(0)
  const [previewId, setPreviewId] = useState<string | null>(null)
  const [sortKey, setSortKey] = useState<SortKey>('name')
  const [sortAsc, setSortAsc] = useState(true)
  const searchRef = useRef<HTMLInputElement>(null)
  const dialogRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (isOpen) {
      setLocalSelected(new Set(selectedIds))
      setSearch('')
      setFocusIdx(0)
      setPreviewId(null)
      setTimeout(() => searchRef.current?.focus(), 50)
    }
  }, [isOpen, selectedIds])

  // Close on Escape
  useEffect(() => {
    if (!isOpen) return
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [isOpen, onClose])

  // Close on outside click
  useEffect(() => {
    if (!isOpen) return
    function onClick(e: MouseEvent) {
      if (dialogRef.current && !dialogRef.current.contains(e.target as Node)) {
        onClose()
      }
    }
    document.addEventListener('mousedown', onClick)
    return () => document.removeEventListener('mousedown', onClick)
  }, [isOpen, onClose])

  const filtered = useMemo(() => {
    let list = files
    if (search.trim()) {
      const q = search.toLowerCase()
      list = list.filter((f) =>
        f.original_filename.toLowerCase().includes(q),
      )
    }
    const sorted = [...list].sort((a, b) => {
      let cmp = 0
      switch (sortKey) {
        case 'name':
          cmp = a.original_filename.localeCompare(b.original_filename)
          break
        case 'rows':
          cmp = (a.row_count ?? 0) - (b.row_count ?? 0)
          break
        case 'columns':
          cmp = a.columns.length - b.columns.length
          break
        case 'date':
          cmp = (a.uploaded_at ?? '').localeCompare(b.uploaded_at ?? '')
          break
      }
      return sortAsc ? cmp : -cmp
    })
    return sorted
  }, [files, search, sortKey, sortAsc])

  const toggle = useCallback((id: string) => {
    setLocalSelected((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }, [])

  function handleSort(key: SortKey) {
    if (sortKey === key) {
      setSortAsc(!sortAsc)
    } else {
      setSortKey(key)
      setSortAsc(true)
    }
  }

  function handleConfirm() {
    onSelect(Array.from(localSelected))
    onClose()
  }

  function handleKeyDown(e: React.KeyboardEvent) {
    if (e.key === 'ArrowDown') {
      e.preventDefault()
      setFocusIdx((i) => Math.min(i + 1, filtered.length - 1))
    } else if (e.key === 'ArrowUp') {
      e.preventDefault()
      setFocusIdx((i) => Math.max(i - 1, 0))
    } else if (e.key === 'Enter' && filtered[focusIdx]) {
      e.preventDefault()
      toggle(filtered[focusIdx].file_id)
    } else if (e.key === 'ArrowRight' && filtered[focusIdx]) {
      e.preventDefault()
      setPreviewId(filtered[focusIdx].file_id)
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault()
      setPreviewId(null)
    }
  }

  const previewFile = previewId ? files.find((f) => f.file_id === previewId) : null

  if (!isOpen) return null

  return (
    <div className="modal-overlay">
      <div
        className={`modal-dialog dataset-picker ${previewFile ? 'dp-with-preview' : ''}`}
        ref={dialogRef}
        role="dialog"
        aria-label="Choose Dataset"
      >
        <div className="modal-header">
          <h3 className="modal-title">Choose Dataset</h3>
          <button type="button" className="modal-close" onClick={onClose} aria-label="Close">×</button>
        </div>

        <div className="dp-content">
          {/* Left: file list */}
          <div className="modal-body dp-list-pane" onKeyDown={handleKeyDown}>
            <div className="dp-search-wrapper">
              <span className="dp-search-icon">🔍</span>
              <input
                ref={searchRef}
                type="text"
                className="dp-search"
                placeholder="Search datasets..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value)
                  setFocusIdx(0)
                }}
              />
            </div>

            {/* Sort controls */}
            <div className="dp-sort-bar">
              {(['name', 'rows', 'columns', 'date'] as SortKey[]).map((key) => (
                <button
                  key={key}
                  type="button"
                  className={`dp-sort-btn ${sortKey === key ? 'dp-sort-active' : ''}`}
                  onClick={() => handleSort(key)}
                >
                  {key}{sortKey === key ? (sortAsc ? ' ↑' : ' ↓') : ''}
                </button>
              ))}
            </div>

            <div className="dp-list">
              {filtered.length === 0 && (
                <div className="dp-empty">No datasets found</div>
              )}
              {filtered.map((file, idx) => {
                const isSelected = localSelected.has(file.file_id)
                const isFocused = idx === focusIdx
                const isPreviewing = previewId === file.file_id
                return (
                  <button
                    key={file.file_id}
                    type="button"
                    className={`dp-item ${isSelected ? 'dp-item-selected' : ''} ${isFocused ? 'dp-item-focused' : ''} ${isPreviewing ? 'dp-item-previewing' : ''}`}
                    onClick={() => toggle(file.file_id)}
                    onMouseEnter={() => setFocusIdx(idx)}
                    onDoubleClick={() => setPreviewId(file.file_id)}
                  >
                    <span className={`dp-checkbox ${isSelected ? 'dp-checkbox-checked' : ''}`}>
                      {isSelected ? '✓' : ''}
                    </span>
                    <div className="dp-item-info">
                      <span className="dp-item-name">{file.original_filename}</span>
                      <span className="dp-item-meta">
                        {file.columns.length > 0 && `${file.columns.length} cols`}
                        {file.row_count != null && ` · ${file.row_count.toLocaleString()} rows`}
                      </span>
                    </div>
                    <button
                      type="button"
                      className="dp-preview-btn"
                      onClick={(e) => {
                        e.stopPropagation()
                        setPreviewId(previewId === file.file_id ? null : file.file_id)
                      }}
                      aria-label="Preview schema"
                    >
                      ⓘ
                    </button>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Right: schema preview panel */}
          {previewFile && (
            <div className="dp-preview-panel">
              <div className="dp-preview-header">
                <h4 className="dp-preview-title">{previewFile.original_filename}</h4>
                <button
                  type="button"
                  className="dp-preview-close"
                  onClick={() => setPreviewId(null)}
                  aria-label="Close preview"
                >×</button>
              </div>

              <div className="dp-preview-stats">
                {previewFile.row_count != null && (
                  <span className="dp-stat">
                    <span className="dp-stat-value">{previewFile.row_count.toLocaleString()}</span>
                    <span className="dp-stat-label">rows</span>
                  </span>
                )}
                <span className="dp-stat">
                  <span className="dp-stat-value">{previewFile.columns.length}</span>
                  <span className="dp-stat-label">columns</span>
                </span>
                <span className="dp-stat">
                  <span className="dp-stat-value">{formatDate(previewFile.uploaded_at)}</span>
                  <span className="dp-stat-label">uploaded</span>
                </span>
              </div>

              {previewFile.columns.length > 0 && (
                <div className="dp-schema-section">
                  <h5 className="dp-schema-heading">Columns</h5>
                  <div className="dp-schema-list">
                    {previewFile.columns.map((col) => (
                      <div key={col} className="dp-schema-col">
                        <code className="dp-schema-name">{col}</code>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="modal-footer">
          <span className="dp-selection-count">
            {localSelected.size} selected
          </span>
          <div className="modal-actions">
            <button type="button" className="btn-secondary" onClick={onClose}>Cancel</button>
            <button type="button" className="btn-primary" onClick={handleConfirm}>Confirm</button>
          </div>
        </div>
      </div>
    </div>
  )
}
