import { apiRequest } from './api'
import { fetchSse } from './sse'
import type {
  FileInfo,
  FileListResponse,
  FileListParams,
  FileDataResponse,
  FileDataParams,
  DeleteFileResponse,
} from '../types/file'
import type { SseEvent } from './sse'

export function fetchFiles(params?: FileListParams): Promise<FileListResponse> {
  const searchParams = new URLSearchParams()
  if (params?.page) searchParams.set('page', String(params.page))
  if (params?.limit) searchParams.set('limit', String(params.limit))
  if (params?.status) searchParams.set('status', params.status)
  if (params?.search) searchParams.set('search', params.search)

  const qs = searchParams.toString()
  return apiRequest<FileListResponse>(`/api/files${qs ? `?${qs}` : ''}`)
}

export function fetchFile(fileId: string): Promise<FileInfo> {
  return apiRequest<FileInfo>(`/api/files/${fileId}`)
}

export function deleteFile(fileId: string): Promise<DeleteFileResponse> {
  return apiRequest<DeleteFileResponse>(`/api/files/${fileId}`, {
    method: 'DELETE',
  })
}

export function fetchFileData(
  fileId: string,
  params?: FileDataParams,
): Promise<FileDataResponse> {
  const searchParams = new URLSearchParams()
  if (params?.page) searchParams.set('page', String(params.page))
  if (params?.limit) searchParams.set('limit', String(params.limit))
  if (params?.sort_by) searchParams.set('sort_by', params.sort_by)
  if (params?.sort_order) searchParams.set('sort_order', params.sort_order)

  const qs = searchParams.toString()
  return apiRequest<FileDataResponse>(
    `/api/files/${fileId}/data${qs ? `?${qs}` : ''}`,
  )
}

export async function uploadFilesSse(
  files: File[],
  onEvent: (event: SseEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const formData = new FormData()
  for (const file of files) {
    formData.append('files', file)
  }

  await fetchSse(
    '/api/files/upload-multi',
    {
      method: 'POST',
      body: formData,
    },
    onEvent,
    signal,
  )
}
