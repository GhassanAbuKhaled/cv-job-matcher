import { expect, it } from 'vitest'
import { isMatchAnswer } from '../lib/types'
import { EXAMPLE, isExampleUnchanged } from './example'

it('raw CV = clean CV with made-up contact lines', () => {
  expect(EXAMPLE.cvClean.startsWith('# [NAME]\n\nSenior DevOps Engineer · München')).toBe(true)
  expect(EXAMPLE.cvRaw).toBe(
    EXAMPLE.cvClean.replace(
      '# [NAME]\n',
      '# Erika Mustermann\n\nerika.mustermann@example.com · +49 151 00000000 · Musterstraße 1, 80331 München\n',
    ),
  )
})

it('job has no employer name', () => {
  expect(EXAMPLE.jobTitle).toBe('DevOps & Developer Infrastructure (m/w/d)')
  expect(EXAMPLE.jobDescription).not.toMatch(/Cs2/)
})

it('saved answer is valid: 86 good', () => {
  expect(isMatchAnswer(EXAMPLE.savedAnswer)).toBe(true)
  expect([EXAMPLE.savedAnswer.score, EXAMPLE.savedAnswer.fit]).toEqual([86, 'good'])
})

it('unchanged only when byte for byte the example', () => {
  const i = { cv_text: EXAMPLE.cvClean, job_title: EXAMPLE.jobTitle, job_description: EXAMPLE.jobDescription }
  expect(isExampleUnchanged(i)).toBe(true)
  expect(isExampleUnchanged({ ...i, cv_text: i.cv_text + ' ' })).toBe(false)
  expect(isExampleUnchanged({ ...i, job_title: 'DevOps' })).toBe(false)
})
