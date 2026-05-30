export type FileStatus = 'uploading' | 'processing' | 'ready' | 'processed' | 'error'

export function isFileReady(status: string | null | undefined): boolean {
  return status === 'processed' || status === 'ready'
}

export interface FileInfo {
  file_id: string
  user_id: string
  original_filename: string
  volume_path: string
  delta_table_path: string | null
  row_count: number | null
  columns: string[]
  status: FileStatus | string | null
  error_message: string | null
  uploaded_at: string
  processed_at: string | null
  metadata: Record<string, unknown>
}

export interface FileListResponse {
  files: FileInfo[]
  total: number
  page: number
  pages: number
}

export interface FileListParams {
  page?: number
  limit?: number
  status?: string
  search?: string
}

export interface FileDataResponse {
  columns: string[]
  data: unknown[][]
  total_rows: number
  page: number
  pages: number
}

export interface FileDataParams {
  page?: number
  limit?: number
  sort_by?: string
  sort_order?: 'asc' | 'desc'
}

export interface DeleteFileResponse {
  success: boolean
  message: string
}

export type UploadStatus = 'idle' | 'uploading' | 'processing' | 'complete' | 'error'

export interface UploadState {
  file: File | null
  progress: number
  status: UploadStatus
  fileId: string | null
  error?: string
}
