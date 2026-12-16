import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { EXAMPLE } from '../example/example'
import { useChecker } from './useChecker'

vi.mock('../lib/api', () => ({
  ensureWarmup: vi.fn(async () => ({ status: 'warming', at: 0 })),
  getWarmup: () => null,
  postMatch: vi.fn(() => new Promise(() => {})),
}))

describe('useChecker', () => {
  it('loadExample: cleaned preview, the example payload, check without consent', () => {
    const { result } = renderHook(() => useChecker({ ownCv: false }))
    act(() => result.current.loadExample())
    expect(result.current.previewText).toBe(EXAMPLE.cvClean)
    expect(result.current.payload).toEqual({
      cv_text: EXAMPLE.cvClean,
      job_title: EXAMPLE.jobTitle,
      job_description: EXAMPLE.jobDescription,
    })
    expect(result.current.isExample).toBe(true)
    expect(result.current.canCheck).toBe(true)
    expect(result.current.canRunLive).toBe(false)
    act(() => result.current.setConsent(true))
    expect(result.current.canRunLive).toBe(true)
  })

  it('an edited example is no longer the example', () => {
    const { result } = renderHook(() => useChecker({ ownCv: true }))
    act(() => result.current.loadExample())
    act(() => result.current.setPreviewText(EXAMPLE.cvClean + '\nMore'))
    expect(result.current.isExample).toBe(false)
    expect(result.current.canCheck).toBe(false)
    act(() => result.current.setConsent(true))
    expect(result.current.canCheck).toBe(true)
    expect(result.current.canRunLive).toBe(false)
  })

  it('launch mode never checks other text', () => {
    const { result } = renderHook(() => useChecker({ ownCv: false }))
    act(() => result.current.loadExample())
    act(() => result.current.setPreviewText('other'))
    act(() => result.current.setConsent(true))
    expect(result.current.canCheck).toBe(false)
    expect(result.current.canRunLive).toBe(false)
  })
})
