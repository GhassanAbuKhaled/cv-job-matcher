import { expect, it } from 'vitest'
import { overLimits } from './limits'

const m = (cv: number, t: number, j: number) => ({
  cv_text: 'a'.repeat(cv),
  job_title: 't'.repeat(t),
  job_description: 'j'.repeat(j),
})

it('limits of doc 14', () => {
  expect(overLimits(m(15000, 1, 1))).toEqual([])
  expect(overLimits(m(15001, 1, 1))).toEqual(['cv'])
  expect(overLimits(m(1, 301, 1))).toEqual(['title'])
  expect(overLimits(m(1, 1, 15001))).toEqual(['job'])
  expect(overLimits(m(14000, 1, 14000))).toEqual(['total'])
})
