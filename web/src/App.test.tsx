import { act, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { en } from './i18n/en'
import { de } from './i18n/de'
import { renderApp } from './test/utils'

const api = vi.hoisted(() => ({
  ensureWarmup: vi.fn(async () => ({ status: 'warming' as const, at: Date.now() })),
  getWarmup: vi.fn(() => null),
  postMatch: vi.fn((_input: unknown, _signal: AbortSignal): Promise<unknown> => new Promise(() => {})),
}))
vi.mock('./lib/api', () => api)

beforeEach(() => {
  // See result.test.tsx: Testing Library needs the fake clock to follow real time under Vitest.
  vi.useFakeTimers({ shouldAdvanceTime: true })
  api.ensureWarmup.mockClear()
  api.postMatch.mockClear()
})
afterEach(() => vi.useRealTimers())

const user = () => userEvent.setup({ advanceTimers: vi.advanceTimersByTime })

async function showSaved(u: ReturnType<typeof user>) {
  await u.click(screen.getAllByRole('button', { name: en['hero.tryExample'] })[0])
  await u.click(screen.getByRole('button', { name: en['checker.showExample'] }))
  await act(() => vi.advanceTimersByTimeAsync(2500))
}

describe('App', () => {
  it('has the sections the header links to', () => {
    renderApp()
    for (const id of ['try', 'how', 'about']) expect(document.getElementById(id)).not.toBeNull()
    expect(screen.getByRole('heading', { level: 2, name: en['how.title'] })).toBeVisible()
    expect(screen.getByRole('heading', { level: 2, name: en['about.title'] })).toBeVisible()
  })

  it('language switch keeps the result and sends nothing new', async () => {
    const u = user()
    renderApp()
    await showSaved(u)
    await u.click(screen.getByRole('button', { name: 'عربي' }))
    expect(document.documentElement.dir).toBe('rtl')
    expect(screen.getByTestId('score')).toHaveTextContent('86')
    expect(document.body).toHaveTextContent('نموذج ذكاء اصطناعي')
    expect(api.postMatch).not.toHaveBeenCalled()
  })

  it('theme switch during a live check keeps loading and does not resend', async () => {
    const u = user()
    renderApp()
    await showSaved(u)
    await u.click(screen.getByRole('checkbox', { name: en['checker.consent'] }))
    await u.click(screen.getByRole('button', { name: en['result.runLive'] }))
    expect(screen.getByTestId('loading')).toBeVisible()
    await u.click(screen.getByRole('button', { name: en['theme.toDark'] }))
    expect(document.documentElement).toHaveClass('dark')
    expect(screen.getByTestId('loading')).toBeVisible()
    expect(api.postMatch).toHaveBeenCalledTimes(1)
  })

  it('numbers on the page', () => {
    renderApp()
    for (const s of ['839', '6,000', 'an AI model', 'large AI model', 'checked a sample by hand', '3.0', '92.3%', '12.8', '+1.8', '+2.0', '88%', '$2.60', 'L4', '0.90', '120'])
      expect(document.body).toHaveTextContent(s)
    expect(document.body.textContent).not.toContain('$97')
  })

  it('German formats numbers', async () => {
    const u = user()
    renderApp()
    await u.click(screen.getByRole('button', { name: 'DE' }))
    expect(screen.getByRole('heading', { level: 2, name: de['how.title'] })).toBeVisible()
    expect(document.body).toHaveTextContent('einem KI-Modell')
    for (const s of ['3,0', '92,3', '6.000', '+1,8']) expect(document.body).toHaveTextContent(s)
  })

  it('makes no claim beyond the data', () => {
    renderApp()
    expect(document.body.textContent).not.toMatch(/bias-free|unbiased|perfect/i)
  })
})
