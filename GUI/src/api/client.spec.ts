import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, request } from './client'

const stubFetch = (impl: (url: string, init: RequestInit) => Promise<Response>) => {
  const fetchMock = vi.fn(impl)
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

const failure = async (promise: Promise<unknown>): Promise<ApiError> => {
  const error = await promise.then(() => null, (reason: unknown) => reason)
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

describe('request', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('returns the parsed body', async () => {
    const fetchMock = stubFetch(async () => json({ data: [] }))
    await expect(request('/led/strips')).resolves.toEqual({ data: [] })
    expect(fetchMock.mock.calls[0][0]).toMatch(/^https?:\/\/.+\/led\/strips$/)
  })

  it('reports a rejected fetch as unreachable', async () => {
    stubFetch(async () => {
      throw new TypeError('Failed to fetch')
    })
    const error = await failure(request('/led/strips'))
    expect(error.kind).toBe('unreachable')
    expect(error.code).toBeUndefined()
  })

  it('keeps the code of a JSON error', async () => {
    stubFetch(async () => json({ error: { code: 'strip_timeout', message: 'x' } }, 504))
    const error = await failure(request('/led/strips'))
    expect(error.kind).toBe('http')
    expect(error.code).toBe('strip_timeout')
  })

  it('has no code for an error with an HTML body', async () => {
    stubFetch(async () => new Response('<html>Bad gateway</html>', { status: 502 }))
    const error = await failure(request('/led/strips'))
    expect(error.kind).toBe('http')
    expect(error.code).toBeUndefined()
  })

  it('reports a success without a JSON body as an http error', async () => {
    stubFetch(async () => new Response('<html></html>', { status: 200 }))
    expect((await failure(request('/led/strips'))).kind).toBe('http')
  })

  it('takes no signal from the caller', () => {
    stubFetch(async () => json({}))
    // @ts-expect-error request() owns the signal for its timeout
    void request('/led/strips', { signal: new AbortController().signal })
  })

  it('sends a JSON content type with a body', async () => {
    const fetchMock = stubFetch(async () => json({}))
    await request('/led/strips/a/power', { method: 'POST', body: '{"on":true}' })
    expect(new Headers(fetchMock.mock.calls[0][1].headers).get('Content-Type')).toBe('application/json')
  })

  it('gives up after 8000 ms', async () => {
    vi.useFakeTimers()
    stubFetch(
      (_url, init) =>
        new Promise((_resolve, reject) => {
          init.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
        }),
    )
    let settled = false
    const result = failure(request('/led/strips')).finally(() => {
      settled = true
    })
    await vi.advanceTimersByTimeAsync(7999)
    expect(settled).toBe(false)
    await vi.advanceTimersByTimeAsync(1)
    expect((await result).kind).toBe('unreachable')
  })
})
