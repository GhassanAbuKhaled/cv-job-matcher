import { describe, expect, it } from 'vitest'
import { errorKey, isRetryable } from './errors'

describe('errorKey', () => {
  it('maps known codes to dictionary keys and unknown ones to null', () => {
    expect(errorKey('limit_ip')).toBe('error.limit_ip')
    expect(errorKey('timeout')).toBe('error.timeout')
    expect(errorKey('bad_response')).toBe('error.bad_response')
    expect(errorKey('weird')).toBeNull()
    expect(errorKey('generic')).toBeNull()
  })
  it('only errors where sending again can help are retryable', () => {
    for (const c of ['network', 'timeout', 'bad_answer', 'bad_response', 'waking_up', 'internal', 'unavailable', 'weird']) expect(isRetryable(c)).toBe(true)
    for (const c of ['limit_ip', 'limit_total', 'too_long', 'missing_fields', 'invalid_request', 'origin_not_allowed']) expect(isRetryable(c)).toBe(false)
  })
})
