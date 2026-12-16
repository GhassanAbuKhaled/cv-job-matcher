// The model's answer (doc 13): 8 keys, sometimes a 9th, `warning`.
export interface LangCheck {
  needed: string
  cv_has: string
  ok: boolean
}

export type Fit = 'good' | 'medium' | 'bad'

export interface MatchAnswer {
  score: number
  fit: Fit
  matching_skills: string[]
  missing_skills: string[]
  experience: string
  german: LangCheck
  english: LangCheck
  tip: string
  warning?: string
}

export interface MatchInput {
  cv_text: string
  job_title: string
  job_description: string
}

const isObj = (x: unknown): x is Record<string, unknown> => typeof x === 'object' && x !== null
const isStrList = (x: unknown) => Array.isArray(x) && x.every((s) => typeof s === 'string')
const isLang = (x: unknown) =>
  isObj(x) && typeof x.needed === 'string' && typeof x.cv_has === 'string' && typeof x.ok === 'boolean'

/** True for a usable answer. Extra keys are allowed (forward compatible). */
export function isMatchAnswer(x: unknown): x is MatchAnswer {
  return (
    isObj(x) &&
    Number.isInteger(x.score) &&
    (x.score as number) >= 0 &&
    (x.score as number) <= 100 &&
    (x.fit === 'good' || x.fit === 'medium' || x.fit === 'bad') &&
    isStrList(x.matching_skills) &&
    isStrList(x.missing_skills) &&
    typeof x.experience === 'string' &&
    isLang(x.german) &&
    isLang(x.english) &&
    typeof x.tip === 'string' &&
    (x.warning === undefined || typeof x.warning === 'string')
  )
}
