import { act, fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { EXAMPLE } from '../../example/example'
import { en } from '../../i18n/en'
import { renderApp, renderWithProviders } from '../../test/utils'
import { ErrorCard } from './ErrorCard'
import { LoadingSteps } from './LoadingSteps'
import { ResultView } from './ResultView'

const api = vi.hoisted(() => ({
  ensureWarmup: vi.fn(async () => ({ status: 'warming' as const, at: Date.now() })),
  getWarmup: vi.fn(() => null),
  postMatch: vi.fn((_input: unknown, _signal: AbortSignal): Promise<unknown> => new Promise(() => {})),
}))
vi.mock('../../lib/api', () => api)

const a = EXAMPLE.savedAnswer

beforeEach(() => {
  vi.useFakeTimers()
  api.ensureWarmup.mockClear()
  api.postMatch.mockClear()
})
afterEach(() => vi.useRealTimers())

describe('ResultView', () => {
  it('score, fit badge with words, chips', () => {
    renderWithProviders(<ResultView answer={{ ...a, fit: 'medium', score: 55 }} saved={false} />)
    expect(screen.getByTestId('score')).toHaveTextContent('55')
    expect(screen.getByTestId('fit-badge')).toHaveTextContent(en['result.fit.medium'])
    for (const s of a.matching_skills) expect(screen.getByTestId('chips-matching')).toHaveTextContent(s)
    for (const s of a.missing_skills) expect(screen.getByTestId('chips-missing')).toHaveTextContent(s)
    expect(screen.getByText(a.experience)).toBeVisible()
    expect(screen.getByText(a.tip)).toBeVisible()
    expect(screen.getByText(en['result.live.label'])).toBeVisible()
  })

  it('saved label and the runLive slot only when saved', () => {
    const { unmount } = renderWithProviders(<ResultView answer={a} saved runLive={<button>slot</button>} />)
    expect(screen.getByText(en['result.saved.label'])).toBeVisible()
    expect(screen.getByRole('button', { name: 'slot' })).toBeVisible()
    unmount()
    renderWithProviders(<ResultView answer={a} saved={false} runLive={<button>slot</button>} />)
    expect(screen.queryByText(en['result.saved.label'])).toBeNull()
    expect(screen.queryByRole('button', { name: 'slot' })).toBeNull()
  })

  it('empty lists, many and long skills, not stated, warning', () => {
    const many = Array.from({ length: 18 }, (_, i) => `Very Long Skill Name Number ${i} (Enterprise Edition)`)
    renderWithProviders(
      <ResultView
        answer={{ ...a, matching_skills: many, missing_skills: [], german: { needed: 'not mentioned', cv_has: 'not stated', ok: true }, warning: 'Long input' }}
        saved={false}
      />,
    )
    expect(screen.getByTestId('chips-missing')).toHaveTextContent(en['result.noneMissing'])
    expect(screen.getAllByTestId('chip')).toHaveLength(18)
    expect(screen.getByText('Long input')).toBeVisible()
    const german = screen.getByTestId('lang-german')
    expect(german).toHaveTextContent('not mentioned')
    expect(german).toHaveTextContent('not stated')
    expect(german).toHaveTextContent(en['result.ok'])
  })

  it('a language that does not fit says so in words', () => {
    renderWithProviders(<ResultView answer={{ ...a, english: { needed: 'C1', cv_has: 'B1', ok: false } }} saved={false} />)
    expect(screen.getByTestId('lang-english')).toHaveTextContent(en['result.notOk'])
  })

  it('disclaimer always; English note only in DE/AR', () => {
    const { unmount } = renderWithProviders(<ResultView answer={a} saved={false} />)
    expect(screen.getByText(en['result.disclaimer'])).toBeVisible()
    expect(screen.queryByText(en['result.englishNote'])).toBeNull()
    unmount()
    renderWithProviders(<ResultView answer={a} saved={false} />, { lang: 'de' })
    expect(screen.getByTestId('english-note')).toBeVisible()
  })
})

describe('LoadingSteps', () => {
  it('three steps in order, wake progress, elapsed after 10 s, cancel', () => {
    const now = Date.now()
    const onCancel = vi.fn()
    renderWithProviders(
      <LoadingSteps state={{ kind: 'loading', mode: 'live', startedAt: now, wakeFrom: now, wakeUntil: now + 85_000, retries: 0 }} onCancel={onCancel} />,
    )
    const steps = screen.getAllByTestId('step')
    expect(steps.map((s) => s.textContent)).toEqual([en['loading.step.wake'], en['loading.step.read'], en['loading.step.compare']])
    expect(steps.map((s) => s.dataset.state)).toEqual(['active', 'todo', 'todo'])
    expect(screen.getByRole('progressbar')).toBeVisible()
    expect(screen.queryByTestId('elapsed')).toBeNull()
    act(() => vi.advanceTimersByTime(10_000))
    expect(screen.getByTestId('elapsed')).toHaveTextContent('10 s')
    act(() => vi.advanceTimersByTime(75_500))
    expect(screen.getAllByTestId('step').map((s) => s.dataset.state)).toEqual(['done', 'active', 'todo'])
    act(() => vi.advanceTimersByTime(2_500))
    expect(screen.getAllByTestId('step').map((s) => s.dataset.state)).toEqual(['done', 'done', 'active'])
    expect(screen.queryByText(en['loading.slow'])).toBeNull()
    act(() => vi.advanceTimersByTime(15_000))
    expect(screen.getByText(en['loading.slow'])).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: en['loading.cancel'] }))
    expect(onCancel).toHaveBeenCalledTimes(1)
  })

  it('the live region names only the active step and the slow hint, never the seconds', () => {
    const now = Date.now()
    renderWithProviders(<LoadingSteps state={{ kind: 'loading', mode: 'live', startedAt: now, wakeFrom: 0, wakeUntil: 0, retries: 0 }} onCancel={() => {}} />)
    expect(screen.getByRole('status').textContent).toBe(en['loading.step.read'])
    act(() => vi.advanceTimersByTime(12_000))
    expect(screen.getByTestId('elapsed')).toHaveTextContent('12 s')
    expect(screen.getByRole('status').textContent).toBe(en['loading.step.compare'])
    act(() => vi.advanceTimersByTime(6_000))
    expect(screen.getByRole('status').textContent).toBe(`${en['loading.step.compare']} ${en['loading.slow']}`)
  })

  it('without a warm-up window, step 1 ticks at once', () => {
    const now = Date.now()
    renderWithProviders(<LoadingSteps state={{ kind: 'loading', mode: 'live', startedAt: now, wakeFrom: 0, wakeUntil: 0, retries: 0 }} onCancel={() => {}} />)
    expect(screen.getAllByTestId('step').map((s) => s.dataset.state)).toEqual(['done', 'active', 'todo'])
    expect(screen.queryByRole('progressbar')).toBeNull()
  })

  it('the saved example ticks through the steps in about 2.5 s, with no cancel', () => {
    const now = Date.now()
    renderWithProviders(<LoadingSteps state={{ kind: 'loading', mode: 'saved', startedAt: now, wakeFrom: 0, wakeUntil: 0, retries: 0 }} onCancel={() => {}} />)
    expect(screen.getByRole('heading', { name: 'Showing the saved answer' })).toBeVisible()
    expect(screen.queryByRole('heading', { name: en['loading.title'] })).toBeNull()
    expect(screen.getAllByTestId('step').map((s) => s.dataset.state)).toEqual(['active', 'todo', 'todo'])
    act(() => vi.advanceTimersByTime(1_000))
    expect(screen.getAllByTestId('step').map((s) => s.dataset.state)).toEqual(['done', 'active', 'todo'])
    act(() => vi.advanceTimersByTime(800))
    expect(screen.getAllByTestId('step').map((s) => s.dataset.state)).toEqual(['done', 'done', 'active'])
    expect(screen.queryByRole('button', { name: en['loading.cancel'] })).toBeNull()
  })
})

describe('ErrorCard', () => {
  it('limit_ip: translated text and "Show the example result", no Try again', () => {
    const onShowExample = vi.fn()
    renderWithProviders(<ErrorCard code="limit_ip" message="Daily limit reached." retryAfterS={3600} onRetry={() => {}} onShowExample={onShowExample} />)
    expect(screen.getByText(en['error.limit_ip'])).toBeVisible()
    expect(screen.queryByText('Daily limit reached.')).toBeNull()
    expect(screen.queryByRole('button', { name: en['error.tryAgain'] })).toBeNull()
    fireEvent.click(screen.getByRole('button', { name: en['checker.showExample'] }))
    expect(onShowExample).toHaveBeenCalledTimes(1)
  })

  it('network: Try again', () => {
    const onRetry = vi.fn()
    renderWithProviders(<ErrorCard code="network" message="" retryAfterS={null} onRetry={onRetry} onShowExample={() => {}} />)
    expect(screen.getByRole('alert')).toHaveTextContent(en['error.network'])
    fireEvent.click(screen.getByRole('button', { name: en['error.tryAgain'] }))
    expect(onRetry).toHaveBeenCalledTimes(1)
  })

  it('an unknown code shows the backend message, else a generic text', () => {
    const { unmount } = renderWithProviders(<ErrorCard code="new_code" message="Something new." retryAfterS={null} onRetry={() => {}} onShowExample={() => {}} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Something new.')
    unmount()
    renderWithProviders(<ErrorCard code="new_code" message="" retryAfterS={null} onRetry={() => {}} onShowExample={() => {}} />)
    expect(screen.getByRole('alert')).toHaveTextContent(en['error.generic'])
  })
})

describe('the example in the page', () => {
  // Testing Library waits on a setTimeout(0) after each event and only advances it under Jest;
  // with Vitest the fake clock must also follow real time, or every click hangs.
  beforeEach(() => {
    vi.useRealTimers()
    vi.useFakeTimers({ shouldAdvanceTime: true })
  })
  const user = () => userEvent.setup({ advanceTimers: vi.advanceTimersByTime })

  async function showSaved(u: ReturnType<typeof user>) {
    renderApp({ ownCv: false })
    await u.click(screen.getAllByRole('button', { name: en['hero.tryExample'] })[0])
    await u.click(screen.getByRole('button', { name: en['checker.showExample'] }))
    await act(() => vi.advanceTimersByTimeAsync(2500))
  }

  it('example in 2 clicks, nothing sent', async () => {
    const u = user()
    await showSaved(u)
    expect(screen.getByTestId('score')).toHaveTextContent('86')
    expect(screen.getByText(en['result.saved.label'])).toBeVisible()
    expect(api.postMatch).not.toHaveBeenCalled()
    expect(api.ensureWarmup).toHaveBeenCalledTimes(1)
    // The warmup has gone out, so the page may only say that no text was sent.
    expect(document.body).not.toHaveTextContent(/nothing (is|was) sent/i)
  })

  it('after "Run it live", keyboard focus moves to the loading heading', async () => {
    const u = user()
    await showSaved(u)
    await u.click(screen.getByRole('checkbox', { name: en['checker.consent'] }))
    await u.click(screen.getByRole('button', { name: en['result.runLive'] }))
    expect(screen.getByRole('heading', { name: en['loading.title'] })).toHaveFocus()
  })

  it('a double click on "Show the example result" runs once', async () => {
    const u = user()
    renderApp({ ownCv: false })
    await u.click(screen.getAllByRole('button', { name: en['hero.tryExample'] })[0])
    const btn = screen.getByRole('button', { name: en['checker.showExample'] })
    await u.dblClick(btn)
    expect(screen.getAllByTestId('loading')).toHaveLength(1)
  })

  it('Run it live needs consent and sends the example exactly', async () => {
    const u = user()
    await showSaved(u)
    const run = screen.getByRole('button', { name: en['result.runLive'] })
    expect(run).toBeDisabled()
    await u.click(screen.getByRole('checkbox', { name: en['checker.consent'] }))
    expect(run).toBeEnabled()
    api.postMatch.mockResolvedValueOnce({ ok: true, answer: { ...a, score: 81 } })
    await u.click(run)
    expect(api.postMatch).toHaveBeenCalledTimes(1)
    expect(api.postMatch).toHaveBeenCalledWith(
      { cv_text: EXAMPLE.cvClean, job_title: EXAMPLE.jobTitle, job_description: EXAMPLE.jobDescription },
      expect.any(AbortSignal),
    )
    await act(() => vi.advanceTimersByTimeAsync(10))
    expect(screen.getByTestId('score')).toHaveTextContent('81')
    expect(screen.getByText(en['result.live.label'])).toBeVisible()
    expect(screen.queryByText(en['result.saved.label'])).toBeNull()
  })

  it('a failed live run shows the error card; Try again re-sends the example', async () => {
    const u = user()
    await showSaved(u)
    await u.click(screen.getByRole('checkbox', { name: en['checker.consent'] }))
    api.postMatch.mockResolvedValueOnce({ ok: false, status: 0, code: 'network', message: '', retryAfterS: null })
    await u.click(screen.getByRole('button', { name: en['result.runLive'] }))
    await act(() => vi.advanceTimersByTimeAsync(10))
    const alert = screen.getByRole('alert')
    expect(alert).toHaveTextContent(en['error.network'])
    await u.click(within(alert.closest('[data-testid=error-card]') as HTMLElement).getByRole('button', { name: en['error.tryAgain'] }))
    expect(api.postMatch).toHaveBeenCalledTimes(2)
    expect(api.postMatch.mock.calls[1][0]).toEqual({ cv_text: EXAMPLE.cvClean, job_title: EXAMPLE.jobTitle, job_description: EXAMPLE.jobDescription })
  })

  it('a limit error offers the saved example again', async () => {
    const u = user()
    await showSaved(u)
    await u.click(screen.getByRole('checkbox', { name: en['checker.consent'] }))
    api.postMatch.mockResolvedValueOnce({ ok: false, status: 429, code: 'limit_ip', message: 'x', retryAfterS: 3600 })
    await u.click(screen.getByRole('button', { name: en['result.runLive'] }))
    await act(() => vi.advanceTimersByTimeAsync(10))
    await u.click(within(screen.getByTestId('error-card')).getByRole('button', { name: en['checker.showExample'] }))
    await act(() => vi.advanceTimersByTimeAsync(2500))
    expect(screen.getByTestId('score')).toHaveTextContent('86')
    expect(screen.getByText(en['result.saved.label'])).toBeVisible()
    expect(api.postMatch).toHaveBeenCalledTimes(1)
  })
})
