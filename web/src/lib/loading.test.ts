import { expect, it } from 'vitest'
import { loadingView, wakeWindow } from './loading'

const S = 1_000_000
const awake = { wakeFrom: 0, wakeUntil: 0 }

// 105 s: from the warmup to a ready model in Modal's EU region (doc 16: a cold request took 110 s).
it('wake window only for a warming warmup under 105 s old', () => {
  expect(wakeWindow({ status: 'warming', at: S }, S + 30_000)).toEqual({ wakeFrom: S, wakeUntil: S + 105_000 })
  expect(wakeWindow({ status: 'warming', at: S }, S + 106_000)).toEqual(awake)
  expect(wakeWindow({ status: 'skipped', at: S }, S + 1)).toEqual(awake)
  expect(wakeWindow(null, S)).toEqual(awake)
})

it('a warmup still on its way counts as waking (the first answer can take 10 s)', () => {
  expect(wakeWindow({ status: 'pending', at: S }, S + 5_000)).toEqual({ wakeFrom: S, wakeUntil: S + 105_000 })
})

it('step 1 with progress while waking', () => {
  const v = loadingView({ now: S + 30_000, startedAt: S + 30_000, wakeFrom: S, wakeUntil: S + 85_000 })
  expect(v.active).toBe(0)
  expect(v.wakeProgress).toBeCloseTo(30 / 85, 2)
})

it('reading 2 s, then comparing; slow hint after 15 s; elapsed from 10 s', () => {
  expect(loadingView({ now: S + 1_999, startedAt: S, ...awake }).active).toBe(1)
  expect(loadingView({ now: S + 2_000, startedAt: S, ...awake }).active).toBe(2)
  expect(loadingView({ now: S + 16_999, startedAt: S, ...awake }).slowHint).toBe(false)
  expect(loadingView({ now: S + 17_000, startedAt: S, ...awake })).toMatchObject({ slowHint: true, showElapsed: true })
  expect(loadingView({ now: S + 9_999, startedAt: S, ...awake }).showElapsed).toBe(false)
})

it('after the wake window, reading starts when the window ends', () => {
  const w = { wakeFrom: S, wakeUntil: S + 85_000 }
  expect(loadingView({ now: S + 86_000, startedAt: S + 10_000, ...w }).active).toBe(1)
  expect(loadingView({ now: S + 87_000, startedAt: S + 10_000, ...w }).active).toBe(2)
})

it('after a throttled background tab, jumps to the right step', () => {
  expect(loadingView({ now: S + 200_000, startedAt: S, wakeFrom: S, wakeUntil: S + 85_000 })).toMatchObject({
    active: 2,
    slowHint: true,
  })
})
