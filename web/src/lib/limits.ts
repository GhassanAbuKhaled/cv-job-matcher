import type { MatchInput } from './types'

// The Edge Function's limits (doc 14), counted like the server: String.length.
export const LIMITS = { cv: 15000, title: 300, job: 15000, total: 28000 } as const
export type LimitKey = keyof typeof LIMITS

export function overLimits(i: MatchInput): LimitKey[] {
  const over: LimitKey[] = []
  if (i.cv_text.length > LIMITS.cv) over.push('cv')
  if (i.job_title.length > LIMITS.title) over.push('title')
  if (i.job_description.length > LIMITS.job) over.push('job')
  if (i.cv_text.length + i.job_title.length + i.job_description.length > LIMITS.total) over.push('total')
  return over
}
