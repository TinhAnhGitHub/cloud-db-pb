import { create } from 'zustand'

export type ToastType = 'info' | 'success' | 'error' | 'warning'

export interface Toast {
  id: string
  type: ToastType
  title: string
  description?: string
  action?: { label: string; onClick: () => void }
  duration?: number
}

interface ToastState {
  toasts: Toast[]
  addToast: (toast: Omit<Toast, 'id'>) => string
  removeToast: (id: string) => void
  clearAll: () => void
}

let toastIdCounter = 0

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],

  addToast(toast) {
    const id = `toast-${++toastIdCounter}`
    const newToast: Toast = { ...toast, id }
    set((state) => ({ toasts: [...state.toasts, newToast] }))

    // Auto-remove after duration (default 5s)
    const duration = toast.duration ?? 5000
    if (duration > 0) {
      setTimeout(() => {
        set((state) => ({
          toasts: state.toasts.filter((t) => t.id !== id),
        }))
      }, duration)
    }

    return id
  },

  removeToast(id) {
    set((state) => ({
      toasts: state.toasts.filter((t) => t.id !== id),
    }))
  },

  clearAll() {
    set({ toasts: [] })
  },
}))

/** Convenience helpers */
export function toast(opts: Omit<Toast, 'id'>) {
  return useToastStore.getState().addToast(opts)
}

export function toastSuccess(title: string, description?: string) {
  return toast({ type: 'success', title, description })
}

export function toastError(title: string, description?: string) {
  return toast({ type: 'error', title, description, duration: 8000 })
}

export function toastInfo(title: string, description?: string) {
  return toast({ type: 'info', title, description })
}
