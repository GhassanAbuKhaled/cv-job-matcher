import { useCallback, useEffect, useRef, useState } from 'react'
import { getWarmup, postMatch } from '../lib/api'
import { MAX_WAKE_RETRIES, SAVED_STEPS_MS, wakeWindow } from '../lib/loading'
import type { MatchAnswer, MatchInput } from '../lib/types'

export type MatchState =
  | { kind: 'idle' }
  | { kind: 'loading'; mode: 'live' | 'saved'; startedAt: number; wakeFrom: number; wakeUntil: number; retries: number }
  | { kind: 'result'; answer: MatchAnswer; saved: boolean }
  | { kind: 'error'; code: string; message: string; retryAfterS: number | null }

export type LoadingState = Extract<MatchState, { kind: 'loading' }>

/**
 * The check as a small state machine. Only one request at a time: a second call while
 * loading is ignored, so a double click never uses two of the visitor's daily checks.
 */
export function useMatch() {
  const [state, setState] = useState<MatchState>({ kind: 'idle' })
  const stateRef = useRef<MatchState>(state)
  const controller = useRef<AbortController | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const runId = useRef(0)

  const set = useCallback((s: MatchState) => {
    stateRef.current = s
    setState(s)
  }, [])

  const stop = useCallback(() => {
    runId.current++
    controller.current?.abort()
    controller.current = null
    clearTimeout(timer.current)
  }, [])

  useEffect(() => stop, [stop])

  const showSaved = useCallback(
    (answer: MatchAnswer) => {
      if (stateRef.current.kind === 'loading') return
      const id = ++runId.current
      set({ kind: 'loading', mode: 'saved', startedAt: Date.now(), wakeFrom: 0, wakeUntil: 0, retries: 0 })
      timer.current = setTimeout(() => {
        if (runId.current === id) set({ kind: 'result', answer, saved: true })
      }, SAVED_STEPS_MS[2])
    },
    [set],
  )

  /** `onAnswer` runs once when a valid answer arrives (not on an error or cancel). */
  const runLive = useCallback(
    (input: MatchInput, onAnswer?: () => void) => {
      if (stateRef.current.kind === 'loading') return
      const id = ++runId.current
      const startedAt = Date.now()
      set({ kind: 'loading', mode: 'live', startedAt, ...wakeWindow(getWarmup(), startedAt), retries: 0 })

      const attempt = async (retries: number) => {
        const c = new AbortController()
        controller.current = c
        const out = await postMatch(input, c.signal)
        if (runId.current !== id) return
        if (out.ok) {
          if (import.meta.env.DEV) console.debug('[cv-match] answer', JSON.stringify(out.answer))
          set({ kind: 'result', answer: out.answer, saved: false })
          onAnswer?.()
          return
        }
        if (out.code === 'waking_up' && retries < MAX_WAKE_RETRIES) {
          // The model is still starting: wait Retry-After, then send again (it does not use a check).
          const waitMs = (out.retryAfterS ?? 60) * 1000
          const now = Date.now()
          set({ kind: 'loading', mode: 'live', startedAt, wakeFrom: now, wakeUntil: now + waitMs, retries: retries + 1 })
          timer.current = setTimeout(() => {
            if (runId.current === id) void attempt(retries + 1)
          }, waitMs)
          return
        }
        set({ kind: 'error', code: out.code, message: out.message, retryAfterS: out.retryAfterS })
      }
      void attempt(0)
    },
    [set],
  )

  const cancel = useCallback(() => {
    stop()
    set({ kind: 'idle' })
  }, [stop, set])

  return { state, runLive, showSaved, cancel, reset: cancel }
}
