/**
 * Centralised, typed HTTP client for the CausalTwin backend.
 *
 * There is deliberately no mock or cached fallback: every failure surfaces as an
 * `ApiError` that the UI renders as an explicit error state.
 */

import type { ValidationErrorItem } from '../domain/types'

export const DEFAULT_API_BASE_URL = 'http://localhost:8000'

export function apiBaseUrl(): string {
  const raw = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.trim()
  return (raw && raw.length > 0 ? raw : DEFAULT_API_BASE_URL).replace(/\/+$/, '')
}

export type ApiErrorKind =
  | 'network' //        backend unreachable (connection refused, CORS, DNS)
  | 'validation' //     HTTP 422: the request was rejected with reasons
  | 'unavailable' //    HTTP 503: no valid evidence package on the server
  | 'too_large' //      HTTP 413
  | 'server' //         any other non-2xx
  | 'parse' //          2xx with a body that is not JSON

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  readonly status: number | null
  /** Human-readable reasons (one per validation problem). */
  readonly details: string[]
  readonly errorType: string | null

  constructor(kind: ApiErrorKind, message: string, status: number | null, details: string[] = [],
    errorType: string | null = null) {
    super(message)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
    this.details = details
    this.errorType = errorType
  }
}

function formatValidationItem(item: ValidationErrorItem): string {
  const loc = item.loc.filter((p) => p !== 'body').join('.')
  const msg = item.msg.replace(/^Value error, /, '')
  return loc ? `${loc}: ${msg}` : msg
}

/** Extract reasons from a FastAPI error body: `{detail: string}` or `{detail: [{loc, msg}]}`. */
export function parseErrorDetails(body: unknown): { details: string[]; type: string | null } {
  if (body && typeof body === 'object' && 'detail' in body) {
    const b = body as { detail: unknown; type?: unknown }
    const type = typeof b.type === 'string' ? b.type : null
    if (typeof b.detail === 'string') return { details: [b.detail], type }
    if (Array.isArray(b.detail)) {
      return {
        details: b.detail.map((d) =>
          d && typeof d === 'object' && 'msg' in d ? formatValidationItem(d as ValidationErrorItem) : String(d)),
        type,
      }
    }
  }
  return { details: [], type: null }
}

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>

export interface ApiClientOptions {
  baseUrl?: string
  fetchImpl?: FetchLike
}

export class ApiClient {
  readonly baseUrl: string
  private readonly fetchImpl: FetchLike

  constructor(opts: ApiClientOptions = {}) {
    this.baseUrl = (opts.baseUrl ?? apiBaseUrl()).replace(/\/+$/, '')
    this.fetchImpl = opts.fetchImpl ?? ((input, init) => fetch(input, init))
  }

  async get<T>(path: string, signal?: AbortSignal): Promise<T> {
    return this.request<T>(path, { method: 'GET', signal })
  }

  async post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
    return this.request<T>(path, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
      signal,
    })
  }

  private async request<T>(path: string, init: RequestInit): Promise<T> {
    let res: Response
    try {
      res = await this.fetchImpl(`${this.baseUrl}${path}`, { ...init, headers: { accept: 'application/json', ...init.headers } })
    } catch (err) {
      if (err instanceof DOMException && err.name === 'AbortError') throw err
      throw new ApiError('network', `Cannot reach the CausalTwin API at ${this.baseUrl}.`, null)
    }
    let body: unknown = null
    const text = await res.text()
    if (text) {
      try {
        body = JSON.parse(text)
      } catch {
        if (res.ok) throw new ApiError('parse', 'The API returned a response that is not JSON.', res.status)
      }
    }
    if (res.ok) return body as T
    const { details, type } = parseErrorDetails(body)
    if (res.status === 422) {
      throw new ApiError('validation', 'The request was rejected by the API.', 422, details, type)
    }
    if (res.status === 503) {
      throw new ApiError('unavailable', 'The optimization evidence package is unavailable on the server.', 503, details,
        type)
    }
    if (res.status === 413) throw new ApiError('too_large', 'The request is too large for the API limits.', 413, details, type)
    throw new ApiError('server', `The API returned HTTP ${res.status}.`, res.status, details, type)
  }
}
