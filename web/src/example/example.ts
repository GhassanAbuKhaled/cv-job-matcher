import cvClean from './cv_clean.md?raw'
import jobDescription from './job_description.md?raw'
import savedAnswerJson from './saved_answer.json'
import { isMatchAnswer, type MatchAnswer, type MatchInput } from '../lib/types'

// The example pair (doc 15): test CV cv_0138 (made up in step 6) and the job ad of pair
// cv_0138_4 (Bundesagentur für Arbeit, employer name taken out). The raw CV gets made-up
// contact lines so the in-browser cleaning has something to show. saved_answer.json is the
// deployed API's answer for this pair, 2026-12-16 (the one real check, doc 15).
const CONTACT =
  '# Erika Mustermann\n\nerika.mustermann@example.com · +49 151 00000000 · Musterstraße 1, 80331 München\n'

if (!isMatchAnswer(savedAnswerJson)) throw new Error('saved_answer.json is not a valid answer')
const savedAnswer: MatchAnswer = savedAnswerJson

export const EXAMPLE = {
  cvRaw: cvClean.replace('# [NAME]\n', CONTACT),
  cvClean,
  jobTitle: 'DevOps & Developer Infrastructure (m/w/d)',
  jobDescription,
  savedAnswer,
} as const

export function isExampleUnchanged(i: MatchInput): boolean {
  return i.cv_text === EXAMPLE.cvClean && i.job_title === EXAMPLE.jobTitle && i.job_description === EXAMPLE.jobDescription
}
