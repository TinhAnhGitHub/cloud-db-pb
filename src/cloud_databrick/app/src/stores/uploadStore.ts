import { create } from 'zustand'

import { uploadFilesSse } from '../services/filesApi'
import { useFilesStore } from './filesStore'
import type { SseEvent } from '../services/sse'

export type UploadItemStatus = 'idle' | 'uploading' | 'processing' | 'complete' | 'error'

export interface UploadItem {
  /** Stable key for this item (filename + timestamp) */
  key: string
  fileName: string
  fileSize: number
  status: UploadItemStatus
  fileId: string | null
  error: string | null
}

interface UploadState {
  /** Upload items list — persists across page navigation */
  items: UploadItem[]
  /** Whether an upload batch is in progress */
  isUploading: boolean

  /** Stash File objects so the SSE upload can access them (not serialised) */
  _fileMap: Map<string, File>

  addFiles: (files: FileList) => void
  startUpload: () => Promise<void>
  cancelUpload: () => void
  clearCompleted: () => void
  clearAll: () => void
  removeItem: (key: string) => void
}

let _abortController: AbortController | null = null

export const useUploadStore = create<UploadState>((set, get) => ({
  items: [],
  isUploading: false,
  _fileMap: new Map(),

  addFiles(fileList: FileList) {
    const newItems: UploadItem[] = []
    const map = get()._fileMap
    for (const file of Array.from(fileList)) {
      const key = `${file.name}-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`
      map.set(key, file)
      newItems.push({
        key,
        fileName: file.name,
        fileSize: file.size,
        status: 'idle',
        fileId: null,
        error: null,
      })
    }
    set({ items: [...get().items, ...newItems] })
  },

  async startUpload() {
    const { items, _fileMap } = get()
    const pending = items.filter((i) => i.status === 'idle')
    if (pending.length === 0) return

    // Mark pending → uploading
    set({
      isUploading: true,
      items: items.map((i) =>
        pending.some((p) => p.key === i.key) ? { ...i, status: 'uploading' as const } : i,
      ),
    })

    const abortController = new AbortController()
    _abortController = abortController

    // Collect File objects for this batch
    const filesToUpload: File[] = []
    for (const p of pending) {
      const file = _fileMap.get(p.key)
      if (file) filesToUpload.push(file)
    }

    function updateItem(predicate: (i: UploadItem) => boolean, patch: Partial<UploadItem>) {
      set({ items: get().items.map((i) => (predicate(i) ? { ...i, ...patch } : i)) })
    }

    try {
      await uploadFilesSse(
        filesToUpload,
        (event: SseEvent) => {
          const { event: eventName, data } = event
          const d = data as Record<string, unknown>

          if (eventName === 'file_uploaded') {
            const fileId = d.file_id as string
            const filename = d.filename as string
            updateItem(
              (i) => i.fileName === filename && (i.status === 'uploading' || i.status === 'idle'),
              { fileId, status: 'processing' },
            )
          } else if (eventName === 'file_complete' || eventName === 'file_ready') {
            const fileId = d.file_id as string
            updateItem((i) => i.fileId === fileId, { status: 'complete' })
          } else if (eventName === 'file_error') {
            const fileId = d.file_id as string
            const message = (d.message as string) ?? 'Upload failed'
            updateItem(
              (i) => i.fileId === fileId || i.fileName === (fileId ?? ''),
              { status: 'error', error: message },
            )
          } else if (eventName === 'upload_complete') {
            void useFilesStore.getState().fetchFiles()
          }
        },
        abortController.signal,
      )
    } catch (err) {
      if (abortController.signal.aborted) return
      const message = err instanceof Error ? err.message : 'Upload failed'
      set({
        items: get().items.map((i) =>
          i.status === 'uploading' ? { ...i, status: 'error' as const, error: message } : i,
        ),
      })
    } finally {
      set({ isUploading: false })
      _abortController = null
    }
  },

  cancelUpload() {
    _abortController?.abort()
    _abortController = null
  },

  clearCompleted() {
    const remaining = get().items.filter((i) => i.status !== 'complete')
    // Clean up file map entries for removed items
    const remainingKeys = new Set(remaining.map((i) => i.key))
    const map = get()._fileMap
    for (const key of map.keys()) {
      if (!remainingKeys.has(key)) map.delete(key)
    }
    set({ items: remaining })
  },

  clearAll() {
    get()._fileMap.clear()
    set({ items: [], isUploading: false })
  },

  removeItem(key: string) {
    get()._fileMap.delete(key)
    set({ items: get().items.filter((i) => i.key !== key) })
  },
}))
