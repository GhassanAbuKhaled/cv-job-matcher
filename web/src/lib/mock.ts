// Dev-only fake of the Edge Function `cv-match`, for screenshots of every state without a
// real call. Enabled with VITE_MOCK=on in `npm run dev`; pick a state with ?mock=<scenario>.
// Never part of a production build (main.tsx imports it behind import.meta.env.DEV).
import { EXAMPLE } from '../example/example'

export type MockScenario = 'warm' | 'cold' | 'waking' | 'limit' | 'bad' | 'html' | 'network'
const SCENARIOS: MockScenario[] = ['warm', 'cold', 'waking', 'limit', 'bad', 'html', 'network']

export function scenarioFromUrl(search = window.location.search): MockScenario {
  const s = new URLSearchParams(search).get('mock') as MockScenario | null
  return s && SCENARIOS.includes(s) ? s : 'warm'
}

const json = (status: number, body: unknown, headers: Record<string, string> = {}) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json', ...headers } })

const wait = (ms: number, signal?: AbortSignal | null) =>
  new Promise<void>((resolve, reject) => {
    const t = setTimeout(resolve, ms)
    signal?.addEventListener('abort', () => {
      clearTimeout(t)
      reject(new DOMException('aborted', 'AbortError'))
    })
  })

export function installMock(scenario: MockScenario): void {
  const realFetch = window.fetch.bind(window)
  let matchCalls = 0
  console.info(`[mock] cv-match is faked: scenario "${scenario}"`)

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
    if (!url.includes('/functions/v1/cv-match')) return realFetch(input, init)
    const body = JSON.parse(String(init?.body ?? '{}')) as { action?: string }
    const signal = init?.signal

    if (body.action === 'warmup') {
      await wait(300, signal)
      return json(200, { status: 'warming' })
    }

    matchCalls++
    switch (scenario) {
      case 'warm':
        await wait(7_000, signal)
        return json(200, EXAMPLE.savedAnswer)
      case 'cold':
        await wait(30_000, signal)
        return json(200, EXAMPLE.savedAnswer)
      case 'waking':
        if (matchCalls === 1) {
          await wait(1_000, signal)
          return json(
            503,
            { error: 'waking_up', message: 'The matcher is waking up. This takes about 1–2 minutes. Please try again in a minute.' },
            { 'Retry-After': '5' },
          )
        }
        await wait(3_000, signal)
        return json(200, EXAMPLE.savedAnswer)
      case 'limit':
        await wait(500, signal)
        return json(
          429,
          { error: 'limit_ip', message: 'You have used your 5 checks for today. Please come back tomorrow.' },
          { 'Retry-After': '3600' },
        )
      case 'bad':
        await wait(2_000, signal)
        return json(502, { error: 'bad_answer', message: 'The matcher did not give a valid answer. Please try again.' })
      case 'html':
        await wait(2_000, signal)
        return new Response('<html><body>504 Gateway Time-out</body></html>', {
          status: 504,
          headers: { 'Content-Type': 'text/html' },
        })
      case 'network':
        await wait(1_000, signal)
        throw new TypeError('Failed to fetch')
    }
  }
}
