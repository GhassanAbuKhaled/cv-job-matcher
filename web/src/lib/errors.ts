import type { Dict } from '../i18n/en'

const KNOWN = [
  'too_long',
  'missing_fields',
  'limit_ip',
  'limit_total',
  'waking_up',
  'bad_answer',
  'warmup_failed',
  'unavailable',
  'invalid_request',
  'origin_not_allowed',
  'internal',
  'network',
  'timeout',
  'bad_response',
] as const

/** The dictionary key for a backend or client error code; null → show the backend's message. */
export function errorKey(code: string): keyof Dict | null {
  return (KNOWN as readonly string[]).includes(code) ? (`error.${code}` as keyof Dict) : null
}

// Sending the same check again cannot help here (doc 13/14); every other error may pass on retry.
const FINAL = new Set(['limit_ip', 'limit_total', 'too_long', 'missing_fields', 'invalid_request', 'origin_not_allowed'])

export function isRetryable(code: string): boolean {
  return !FINAL.has(code)
}
