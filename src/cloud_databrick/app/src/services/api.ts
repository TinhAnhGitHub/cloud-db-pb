export class ApiError extends Error {
  statusCode: number

  constructor(message: string, statusCode: number) {
    super(message)
    this.statusCode = statusCode
  }
}

export async function apiRequest<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  })

  if (!response.ok) {
    let message = `Request failed with status ${response.status}`

    try {
      const payload = (await response.json()) as
        | { detail?: string; error?: string }
        | undefined
      if (payload?.detail) {
        message = payload.detail
      } else if (payload?.error) {
        message = payload.error
      }
    } catch {
      // Keep default fallback message when response body is not JSON.
    }

    throw new ApiError(message, response.status)
  }

  return (await response.json()) as T
}
