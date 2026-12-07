import config from '../../config.json'
import { buildBaseUrl } from './baseUrl'

const TIMEOUT_MS = 8000
const BASE_URL = buildBaseUrl(config.server.baseUrl, config.server.port)

export class ApiError extends Error {
  readonly kind: 'unreachable' | 'http'
  readonly code?: string

  constructor(kind: 'unreachable' | 'http', code?: string) {
    super(code ?? kind)
    this.name = 'ApiError'
    this.kind = kind
    this.code = code
  }
}

export async function request<T>(path: string, init: Omit<RequestInit, 'signal'> = {}): Promise<T> {
  const headers = new Headers(init.headers)
  if (init.body) headers.set('Content-Type', 'application/json')

  const abort = new AbortController()
  const timer = setTimeout(() => abort.abort(), TIMEOUT_MS)
  let response: Response
  let text: string
  try {
    response = await fetch(`${BASE_URL}${path}`, { ...init, headers, signal: abort.signal })
    text = await response.text()
  } catch {
    throw new ApiError('unreachable')
  } finally {
    clearTimeout(timer)
  }

  const body = parseJson(text)
  if (!response.ok) throw new ApiError('http', errorCode(body))
  if (body === undefined) throw new ApiError('http')
  return body as T
}

function parseJson(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return undefined
  }
}

function errorCode(body: unknown): string | undefined {
  const code = (body as { error?: { code?: unknown } } | null | undefined)?.error?.code
  return typeof code === 'string' ? code : undefined
}
