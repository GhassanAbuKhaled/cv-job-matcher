import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { EXAMPLE } from '../example/example'
import { ensureWarmup, getWarmup, postMatch, resetApiForTests } from './api'

vi.mock('../config', () => ({
  config: { supabaseUrl: 'https://x.supabase.co', publishableKey: 'pk', ownCv: false, mock: false, links: {} },
}))

const fetchMock = vi.fn()
const input = { cv_text: 'c', job_title: 't', job_description: 'd' }
const res = (status: number, body: string, headers: Record<string, string> = {}) =>
  new Response(body, { status, headers })
const sig = () => new AbortController().signal
const hangUntilAborted = (_url: string, init: RequestInit) =>
  new Promise((_, reject) => {
    init.signal?.addEventListener('abort', () => reject(new DOMException('aborted', 'AbortError')))
  })

beforeEach(() => {
  fetchMock.mockReset()
  vi.stubGlobal('fetch', fetchMock)
  resetApiForTests()
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('postMatch', () => {
  it('posts the match body with apikey', async () => {
    fetchMock.mockResolvedValue(res(200, JSON.stringify(EXAMPLE.savedAnswer)))
    expect(await postMatch(input, sig())).toEqual({ ok: true, answer: EXAMPLE.savedAnswer })
    const [url, init] = fetchMock.mock.calls[0]
    // Pinned to Frankfurt: by default Supabase runs the function in the region closest to the visitor.
    expect(url).toBe('https://x.supabase.co/functions/v1/cv-match?forceFunctionRegion=eu-central-1')
    expect(init.method).toBe('POST')
    expect(init.headers).toMatchObject({ apikey: 'pk', 'Content-Type': 'application/json' })
    expect(JSON.parse(init.body)).toEqual({ action: 'match', ...input })
  })

  it('backend error with Retry-After', async () => {
    fetchMock.mockResolvedValue(
      res(503, '{"error":"waking_up","message":"The matcher is waking up."}', { 'Retry-After': '60' }),
    )
    expect(await postMatch(input, sig())).toEqual({
      ok: false, status: 503, code: 'waking_up', message: 'The matcher is waking up.', retryAfterS: 60,
    })
  })

  it('HTML error page → bad_response', async () => {
    fetchMock.mockResolvedValue(res(504, '<html>Gateway Timeout</html>', { 'Content-Type': 'text/html' }))
    expect(await postMatch(input, sig())).toMatchObject({ ok: false, status: 504, code: 'bad_response' })
  })

  it('200 with a wrong shape → bad_answer', async () => {
    fetchMock.mockResolvedValue(res(200, '{"score":"high"}'))
    expect(await postMatch(input, sig())).toMatchObject({ ok: false, code: 'bad_answer' })
  })

  it('network error', async () => {
    fetchMock.mockRejectedValue(new TypeError('Failed to fetch'))
    expect(await postMatch(input, sig())).toMatchObject({ ok: false, status: 0, code: 'network' })
  })

  it('timeout after 160 s', async () => {
    vi.useFakeTimers()
    fetchMock.mockImplementation(hangUntilAborted)
    const p = postMatch(input, sig())
    await vi.advanceTimersByTimeAsync(160_000)
    expect(await p).toMatchObject({ ok: false, code: 'timeout' })
  })

  it('not yet a timeout at 159 s', async () => {
    vi.useFakeTimers()
    let settled = false
    fetchMock.mockImplementation(hangUntilAborted)
    void postMatch(input, sig()).then(() => (settled = true))
    await vi.advanceTimersByTimeAsync(159_000)
    expect(settled).toBe(false)
  })

  it('aborted by the caller', async () => {
    const c = new AbortController()
    fetchMock.mockImplementation(hangUntilAborted)
    const p = postMatch(input, c.signal)
    c.abort()
    expect(await p).toMatchObject({ ok: false, code: 'aborted' })
  })
})

describe('warmup', () => {
  it('is sent once and never throws', async () => {
    fetchMock.mockResolvedValue(res(200, '{"status":"warming"}'))
    const a = await ensureWarmup()
    const b = await ensureWarmup()
    expect(fetchMock).toHaveBeenCalledTimes(1)
    expect(a.status).toBe('warming')
    expect(b).toBe(a)
    expect(getWarmup()).toBe(a)
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ action: 'warmup' })
    expect(fetchMock.mock.calls[0][0]).toBe('https://x.supabase.co/functions/v1/cv-match?forceFunctionRegion=eu-central-1')
    resetApiForTests()
    fetchMock.mockRejectedValue(new TypeError('x'))
    expect((await ensureWarmup()).status).toBe('error')
  })

  it('is known as pending from the moment it is sent', async () => {
    let answer!: (r: Response) => void
    fetchMock.mockReturnValue(new Promise<Response>((r) => (answer = r)))
    const sent = Date.now()
    const p = ensureWarmup()
    const pending = getWarmup()
    expect(pending?.status).toBe('pending')
    expect(pending!.at).toBeGreaterThanOrEqual(sent)
    answer(res(200, '{"status":"warming"}'))
    expect(await p).toEqual({ status: 'warming', at: pending!.at })
    expect(getWarmup()).toEqual({ status: 'warming', at: pending!.at })
  })

  it('skipped stays skipped', async () => {
    fetchMock.mockResolvedValue(res(200, '{"status":"skipped","reason":"recent"}'))
    expect((await ensureWarmup()).status).toBe('skipped')
  })
})
