import { useCallback } from 'react'
import { useUploadStore } from '../stores/uploadStore'

export function UploadPage() {
  const items = useUploadStore((s) => s.items)
  const isUploading = useUploadStore((s) => s.isUploading)
  const addFiles = useUploadStore((s) => s.addFiles)
  const startUpload = useUploadStore((s) => s.startUpload)
  const cancelUpload = useUploadStore((s) => s.cancelUpload)
  const clearAll = useUploadStore((s) => s.clearAll)
  const clearCompleted = useUploadStore((s) => s.clearCompleted)

  const handleFiles = useCallback(
    (fileList: FileList | null) => {
      if (!fileList) return
      addFiles(fileList)
    },
    [addFiles],
  )

  const handleUpload = useCallback(() => {
    void startUpload()
  }, [startUpload])

  return (
    <section className="page-card">
      <h2 className="page-title">Upload Files</h2>
      <p className="page-description">Upload one or more CSV files. Files will be processed and made available for chat.</p>

      <div
        className="upload-dropzone"
        onDragOver={(e) => { e.preventDefault(); e.currentTarget.classList.add('dropzone-active') }}
        onDragLeave={(e) => { e.currentTarget.classList.remove('dropzone-active') }}
        onDrop={(e) => {
          e.preventDefault()
          e.currentTarget.classList.remove('dropzone-active')
          handleFiles(e.dataTransfer.files)
        }}
      >
        <p className="dropzone-text">Drag and drop CSV files here</p>
        <p className="dropzone-hint">or click to browse</p>
        <input
          type="file"
          accept=".csv"
          multiple
          className="dropzone-input"
          onChange={(e) => handleFiles(e.target.files)}
        />
      </div>

      {items.length > 0 && (
        <div className="upload-list">
          <div className="upload-list-header">
            <h3 className="upload-list-title">Files</h3>
            <div className="upload-summary">
              <span className="upload-summary-item">{items.length} total</span>
              {items.filter((i) => i.status === 'complete').length > 0 && (
                <span className="upload-summary-item">
                  ✓ {items.filter((i) => i.status === 'complete').length} done
                </span>
              )}
              {items.filter((i) => i.status === 'error').length > 0 && (
                <span className="upload-summary-item" style={{ color: 'var(--danger)' }}>
                  ✕ {items.filter((i) => i.status === 'error').length} failed
                </span>
              )}
            </div>
            <div className="upload-list-actions">
              <button
                className="btn-primary"
                onClick={handleUpload}
                disabled={isUploading || items.every((i) => i.status !== 'idle')}
              >
                {isUploading ? 'Uploading...' : 'Upload All'}
              </button>
              {isUploading && (
                <button className="btn-secondary" onClick={cancelUpload}>
                  Cancel
                </button>
              )}
              {!isUploading && items.some((i) => i.status !== 'idle') && (
                <>
                  <button className="btn-secondary" onClick={clearCompleted}>
                    Clear Done
                  </button>
                  <button className="btn-secondary" onClick={clearAll}>
                    Clear All
                  </button>
                </>
              )}
            </div>
          </div>

          <ul className="upload-items">
            {items.map((item) => (
              <li key={item.key} className="upload-item">
                <span className="upload-item-name">{item.fileName}</span>
                <span className="upload-item-size">
                  {(item.fileSize / 1024).toFixed(1)} KB
                </span>
                <span className={`status-badge status-${item.status}`}>
                  {item.status}
                </span>
                {item.error && <span className="upload-item-error">{item.error}</span>}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}
