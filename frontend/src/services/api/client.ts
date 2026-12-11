import { ApiError } from './errors'
import { tokenStore } from './auth'

const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000/api/v1').replace(/\/$/, '')
type RequestOptions = Omit<RequestInit, 'body'> & { body?: unknown }

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const tokens = tokenStore.read()
  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (options.body !== undefined) headers.set('Content-Type', 'application/json')
  if (tokens?.access) headers.set('Authorization', `Bearer ${tokens.access}`)
  const response = await fetch(`${baseUrl}${path.startsWith('/') ? path : `/${path}`}`, { ...options, headers, body: options.body === undefined ? undefined : JSON.stringify(options.body) })
  if (response.status === 204) return undefined as T
  const payload: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const message = typeof payload === 'object' && payload && 'detail' in payload && typeof payload.detail === 'string' ? payload.detail : `Request failed (${response.status})`
    throw new ApiError(message, response.status, undefined, payload)
  }
  return payload as T
}

export type ApiList<T> = { count: number; next: string | null; previous: string | null; results: T[] }
