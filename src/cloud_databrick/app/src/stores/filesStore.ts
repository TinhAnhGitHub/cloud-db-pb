import { create } from 'zustand'

import { fetchFiles, deleteFile as deleteFileApi } from '../services/filesApi'
import type { FileInfo, FileListParams } from '../types/file'
import { isFileReady } from '../types/file'

interface FilesState {
  files: FileInfo[]
  total: number
  page: number
  pages: number
  isLoading: boolean
  error: string | null
  selectedFileId: string | null
  selectedFileIds: string[]
  search: string
  statusFilter: string

  fetchFiles: (params?: FileListParams) => Promise<void>
  selectFile: (fileId: string) => void
  toggleFileSelection: (fileId: string) => void
  clearFileSelection: () => void
  setSearch: (search: string) => void
  setStatusFilter: (status: string) => void
  deleteFile: (fileId: string) => Promise<void>
}

export const useFilesStore = create<FilesState>((set, get) => ({
  files: [],
  total: 0,
  page: 1,
  pages: 0,
  isLoading: false,
  error: null,
  selectedFileId: null,
  selectedFileIds: [],
  search: '',
  statusFilter: '',

  async fetchFiles(params?: FileListParams) {
    set({ isLoading: true, error: null })
    try {
      const result = await fetchFiles(params)
      set({
        files: result.files,
        total: result.total,
        page: result.page,
        pages: result.pages,
        isLoading: false,
      })
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to load files'
      set({ isLoading: false, error: message })
    }
  },

  selectFile(fileId: string) {
    set({ selectedFileId: fileId })
  },

  toggleFileSelection(fileId: string) {
    const { selectedFileIds } = get()
    if (selectedFileIds.includes(fileId)) {
      set({ selectedFileIds: selectedFileIds.filter((id) => id !== fileId) })
    } else {
      set({ selectedFileIds: [...selectedFileIds, fileId] })
    }
  },

  clearFileSelection() {
    set({ selectedFileIds: [], selectedFileId: null })
  },

  setSearch(search: string) {
    set({ search })
  },

  setStatusFilter(statusFilter: string) {
    set({ statusFilter })
  },

  async deleteFile(fileId: string) {
    try {
      await deleteFileApi(fileId)
      const { files } = get()
      set({ files: files.filter((f) => f.file_id !== fileId) })
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Failed to delete file'
      set({ error: message })
      throw error
    }
  },
}))

export { isFileReady }
