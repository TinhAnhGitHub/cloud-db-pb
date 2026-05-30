import { create } from 'zustand'

interface ChatState {
  selectedFileIds: string[]

  setSelectedFileIds: (ids: string[]) => void
  addFileId: (id: string) => void
  removeFileId: (id: string) => void
  clearFileIds: () => void
}

export const useChatStore = create<ChatState>((set) => ({
  selectedFileIds: [],

  setSelectedFileIds(ids: string[]) {
    set({ selectedFileIds: ids })
  },

  addFileId(id: string) {
    set((state) => ({
      selectedFileIds: state.selectedFileIds.includes(id)
        ? state.selectedFileIds
        : [...state.selectedFileIds, id],
    }))
  },

  removeFileId(id: string) {
    set((state) => ({
      selectedFileIds: state.selectedFileIds.filter((fid) => fid !== id),
    }))
  },

  clearFileIds() {
    set({ selectedFileIds: [] })
  },
}))
