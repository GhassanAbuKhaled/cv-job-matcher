import { act, renderHook } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { EXAMPLE } from '../example/example'
import type { MatchOutcome } from '../lib/api'
import { useMatch } from './useMatch'

const postMatch = vi.fn<(i: unknown, s: AbortSignal) => Promise<MatchOutcome>>()
vi.mock('../lib/api', () => ({
  postMatch: (i: unknown, s: AbortSignal) => postMatch(i, s),
  getWarmup: () => null,
}))

const input = { cv_text: 'c', job_title: 't', job_description: 'd' }
const ok: MatchOutcome = { ok: true, answer: EXAMPLE.savedAnswer }
const waking: MatchOutcome = { ok: false, status: 503, code: 'waking_up', message: 'waking', retryAfterS: 60 }

beforeEach(() => {
  vi.useFakeTimers()
  postMatch.mockReset()
})
afterEach(() => vi.useRealTimers())

describe('useMatch', () => {
  it('saved: result after 2.5 s, nothing sent', async () => {
    const { result } = renderHook(() => useMatch())
    act(() => result.current.showSaved(EXAMPLE.savedAnswer))
    expect(result.current.state).toMatchObject({ kind: 'loading', mode: 'saved' })
    await act(() => vi.advanceTimersByTimeAsync(2_499))
    expect(result.current.state.kind).toBe('loading')
    await act(() => vi.advanceTimersByTimeAsync(1))
    expect(result.current.state).toEqual({ kind: 'result', answer: EXAMPLE.savedAnswer, saved: true })
    expect(postMatch).not.toHaveBeenCalled()
  })

  it('live ok', async () => {
    postMatch.mockResolvedValue(ok)
    const { result } = renderHook(() => useMatch())
    await act(async () => result.current.runLive(input))
    expect(result.current.state).toEqual({ kind: 'result', answer: EXAMPLE.savedAnswer, saved: false })
    expect(postMatch).toHaveBeenCalledWith(input, expect.any(AbortSignal))
  })

  it('waking_up twice then ok: 3 calls, wake window = Retry-After', async () => {
    postMatch.mockResolvedValueOnce(waking).mockResolvedValueOnce(waking).mockResolvedValueOnce(ok)
    const { result } = renderHook(() => useMatch())
    await act(async () => result.current.runLive(input))
    const s = result.current.state
    expect(s).toMatchObject({ kind: 'loading', retries: 1 })
    if (s.kind === 'loading') expect(s.wakeUntil - s.wakeFrom).toBe(60_000)
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(result.current.state).toMatchObject({ kind: 'loading', retries: 2 })
    await act(() => vi.advanceTimersByTimeAsync(60_000))
    expect(postMatch).toHaveBeenCalledTimes(3)
    expect(result.current.state).toMatchObject({ kind: 'result', saved: false })
  })

  it('waking_up three times → error waking_up', async () => {
    postMatch.mockResolvedValue(waking)
    const { result } = renderHook(() => useMatch())
    await act(async () => result.current.runLive(input))
    await act(() => vi.advanceTimersByTimeAsync(120_000))
    expect(postMatch).toHaveBeenCalledTimes(3)
    expect(result.current.state).toMatchObject({ kind: 'error', code: 'waking_up' })
  })

  it('a second runLive while loading is ignored', async () => {
    postMatch.mockImplementation(() => new Promise(() => {}))
    const { result } = renderHook(() => useMatch())
    act(() => result.current.runLive(input))
    act(() => result.current.runLive(input))
    act(() => result.current.showSaved(EXAMPLE.savedAnswer))
    expect(postMatch).toHaveBeenCalledTimes(1)
    expect(result.current.state).toMatchObject({ kind: 'loading', mode: 'live' })
  })

  it('cancel aborts and goes idle', async () => {
    let signal: AbortSignal | undefined
    postMatch.mockImplementation((_i, s) => {
      signal = s
      return new Promise(() => {})
    })
    const { result } = renderHook(() => useMatch())
    act(() => result.current.runLive(input))
    act(() => result.current.cancel())
    expect(signal?.aborted).toBe(true)
    expect(result.current.state).toEqual({ kind: 'idle' })
  })

  it('limit_ip → error with retryAfterS', async () => {
    postMatch.mockResolvedValue({ ok: false, status: 429, code: 'limit_ip', message: 'used', retryAfterS: 3600 })
    const { result } = renderHook(() => useMatch())
    await act(async () => result.current.runLive(input))
    expect(result.current.state).toEqual({ kind: 'error', code: 'limit_ip', message: 'used', retryAfterS: 3600 })
  })

  it('cancel during the wait between retries sends nothing more', async () => {
    postMatch.mockResolvedValue(waking)
    const { result } = renderHook(() => useMatch())
    await act(async () => result.current.runLive(input))
    act(() => result.current.cancel())
    await act(() => vi.advanceTimersByTimeAsync(120_000))
    expect(postMatch).toHaveBeenCalledTimes(1)
    expect(result.current.state).toEqual({ kind: 'idle' })
  })

  it('an aborted request after cancel does not overwrite idle', async () => {
    let resolve: (o: MatchOutcome) => void = () => {}
    postMatch.mockImplementation(() => new Promise((r) => (resolve = r)))
    const { result } = renderHook(() => useMatch())
    act(() => result.current.runLive(input))
    act(() => result.current.cancel())
    await act(async () => resolve({ ok: false, status: 0, code: 'aborted', message: '', retryAfterS: null }))
    expect(result.current.state).toEqual({ kind: 'idle' })
  })
})
