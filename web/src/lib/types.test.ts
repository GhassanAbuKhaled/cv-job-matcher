import { describe, expect, it } from 'vitest'
import { isMatchAnswer } from './types'

const ok = {
  score: 86,
  fit: 'good',
  matching_skills: ['Linux'],
  missing_skills: [],
  experience: 'x',
  german: { needed: 'B2 required', cv_has: 'C2', ok: true },
  english: { needed: 'not mentioned', cv_has: 'not stated', ok: true },
  tip: 'y',
}

describe('isMatchAnswer', () => {
  it('accepts a valid answer, also with warning', () => {
    expect(isMatchAnswer(ok)).toBe(true)
    expect(isMatchAnswer({ ...ok, warning: 'Long input' })).toBe(true)
  })

  it.each([
    { ...ok, score: 101 },
    { ...ok, score: 86.5 },
    { ...ok, fit: 'great' },
    { ...ok, matching_skills: 'Linux' },
    { ...ok, german: { needed: 'B2', cv_has: 'C2' } },
    { ...ok, tip: 3 },
    null,
    'text',
  ])('refuses %j', (x) => expect(isMatchAnswer(x)).toBe(false))
})
