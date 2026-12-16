// The three loading steps follow the clock and the warmup, not the request itself
// (the page cannot see inside it). Pure functions of `now`, so a throttled background
// tab shows the right step as soon as it is visible again.
import type { WarmupState } from './api'

// From the warmup to a ready model in Modal's EU region: about 104 s (doc 16; in the US it was 89 s).
export const WAKE_MS = 105_000
export const READING_MS = 2_000
export const SLOW_HINT_MS = 15_000
export const ELAPSED_FROM_MS = 10_000
export const SAVED_STEPS_MS = [800, 1600, 2500] as const
export const MAX_WAKE_RETRIES = 2

export interface LoadingView {
  /** 0 waking up, 1 reading, 2 comparing */
  active: 0 | 1 | 2
  wakeProgress: number
  slowHint: boolean
  showElapsed: boolean
}

/** The time the model is probably still loading: a `warming` (or still `pending`) warmup less than WAKE_MS ago. */
export function wakeWindow(w: WarmupState | null, startedAt: number): { wakeFrom: number; wakeUntil: number } {
  if ((w?.status === 'warming' || w?.status === 'pending') && startedAt < w.at + WAKE_MS) return { wakeFrom: w.at, wakeUntil: w.at + WAKE_MS }
  return { wakeFrom: 0, wakeUntil: 0 }
}

export function loadingView(i: { now: number; startedAt: number; wakeFrom: number; wakeUntil: number }): LoadingView {
  const showElapsed = i.now - i.startedAt >= ELAPSED_FROM_MS
  if (i.now < i.wakeUntil) {
    const p = (i.now - i.wakeFrom) / (i.wakeUntil - i.wakeFrom)
    return { active: 0, wakeProgress: Math.min(1, Math.max(0, p)), slowHint: false, showElapsed }
  }
  const t0 = Math.max(i.startedAt, i.wakeUntil)
  if (i.now - t0 < READING_MS) return { active: 1, wakeProgress: 1, slowHint: false, showElapsed }
  return { active: 2, wakeProgress: 1, slowHint: i.now - t0 - READING_MS >= SLOW_HINT_MS, showElapsed }
}
