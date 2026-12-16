// Client for the Supabase Edge Function `cv-match` (doc 14). The page never calls Modal.
import { config } from '../config'
import { isMatchAnswer, type MatchAnswer, type MatchInput } from './types'

export const CLIENT_TIMEOUT_MS = 160_000

/** `pending` while the warmup is on its way: its first answer took 10 s in the real check (doc 15). */
export type WarmupState = { status: 'pending' | 'warming' | 'skipped' | 'error'; at: number }

export type MatchOutcome =
  | { ok: true; answer: MatchAnswer }
  | { ok: false; status: number; code: string; message: string; retryAfterS: number | null }

// Supabase runs a function in the region closest to the visitor unless it is pinned. Pinned to
// Frankfurt, so the texts are handled in the EU wherever the visitor is (doc 16). The query
// parameter is Supabase's way for browsers (a header would need a CORS change).
export const FUNCTION_REGION = 'eu-central-1'
const endpoint = () => `${config.supabaseUrl}/functions/v1/cv-match?forceFunctionRegion=${FUNCTION_REGION}`
const headers = () => ({ apikey: config.publishableKey, 'Content-Type': 'application/json' })

let warmup: Promise<WarmupState> | null = null
let warmupState: WarmupState | null = null

/** Wakes the model once per page life. Never throws; the answer is only used for the loading steps. */
export function ensureWarmup(): Promise<WarmupState> {
  if (!warmup) {
    const at = Date.now()
    warmupState = { status: 'pending', at }
    warmup = fetch(endpoint(), { method: 'POST', headers: headers(), body: JSON.stringify({ action: 'warmup' }) })
      .then(async (r) => {
        const body = (await r.json().catch(() => null)) as { status?: string } | null
        const status = r.ok && body?.status === 'warming' ? 'warming' : r.ok && body?.status === 'skipped' ? 'skipped' : 'error'
        return { status, at } as WarmupState
      })
      .catch(() => ({ status: 'error', at }) as WarmupState)
      .then((s) => (warmupState = s))
  }
  return warmup
}

export function getWarmup(): WarmupState | null {
  return warmupState
}

export function resetApiForTests(): void {
  warmup = null
  warmupState = null
}

const fail = (status: number, code: string, message = '', retryAfterS: number | null = null): MatchOutcome => ({
  ok: false,
  status,
  code,
  message,
  retryAfterS,
})

/** One check. Every failure is a result, never an exception. */
export async function postMatch(input: MatchInput, signal: AbortSignal): Promise<MatchOutcome> {
  // One controller for the caller's signal and the 160 s timer (AbortSignal.any is missing in older Safari).
  const controller = new AbortController()
  let timedOut = false
  const timer = setTimeout(() => {
    timedOut = true
    controller.abort()
  }, CLIENT_TIMEOUT_MS)
  const onAbort = () => controller.abort()
  if (signal.aborted) controller.abort()
  else signal.addEventListener('abort', onAbort, { once: true })

  try {
    const r = await fetch(endpoint(), {
      method: 'POST',
      headers: headers(),
      body: JSON.stringify({ action: 'match', ...input }),
      signal: controller.signal,
    })
    const text = await r.text()
    let body: unknown
    try {
      body = JSON.parse(text)
    } catch {
      return fail(r.status, 'bad_response')
    }
    if (r.ok) return isMatchAnswer(body) ? { ok: true, answer: body } : fail(r.status, 'bad_answer')
    const b = (body ?? {}) as { error?: unknown; message?: unknown }
    const retry = Number.parseInt(r.headers.get('Retry-After') ?? '', 10)
    return fail(
      r.status,
      typeof b.error === 'string' ? b.error : 'bad_response',
      typeof b.message === 'string' ? b.message : '',
      Number.isFinite(retry) ? retry : null,
    )
  } catch {
    if (timedOut) return fail(0, 'timeout')
    if (signal.aborted) return fail(0, 'aborted')
    return fail(0, 'network')
  } finally {
    clearTimeout(timer)
    signal.removeEventListener('abort', onAbort)
  }
}
