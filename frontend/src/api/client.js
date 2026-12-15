const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000')
  .replace(/\/+$/, '')

export class ApiError extends Error {
  constructor(status = null) {
    super(status === null ? 'The API could not be reached.' : `API request failed (${status}).`)
    this.name = 'ApiError'
    this.status = status
  }
}

export async function apiRequest(path, options = {}) {
  const normalizedPath = path.startsWith('/') ? path : `/${path}`
  let response

  try {
    response = await fetch(`${API_BASE_URL}${normalizedPath}`, {
      ...options,
      credentials: 'include',
    })
  } catch {
    throw new ApiError()
  }

  if (!response.ok) {
    throw new ApiError(response.status)
  }

  if (response.status === 204) {
    return null
  }

  return response.json()
}
