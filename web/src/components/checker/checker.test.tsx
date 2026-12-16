import { fireEvent, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { EXAMPLE } from '../../example/example'
import { ar } from '../../i18n/ar'
import { de } from '../../i18n/de'
import { en } from '../../i18n/en'
import { renderApp } from '../../test/utils'

const api = vi.hoisted(() => ({
  ensureWarmup: vi.fn(async () => ({ status: 'warming' as const, at: Date.now() })),
  getWarmup: vi.fn(() => null),
  postMatch: vi.fn(() => new Promise(() => {})),
}))
vi.mock('../../lib/api', () => api)

beforeEach(() => {
  api.ensureWarmup.mockClear()
  api.postMatch.mockClear()
})

/** The own-CV box: "I am checking my own CV." and the consent. */
const OWN_CONSENT = `${en['checker.consentOwn']} ${en['checker.consent']}`

const cvText = 'Max Mustermann\nmax@example.com\n\nJava Developer, 5 Jahre Erfahrung mit Spring Boot.'

async function fillOwn(user: ReturnType<typeof userEvent.setup>, cv = cvText) {
  fireEvent.change(await screen.findByLabelText(en['checker.cv.label']), { target: { value: cv } })
  await user.type(screen.getByLabelText(en['checker.job.title']), 'Java Entwickler (m/w/d)')
  fireEvent.change(screen.getByLabelText(en['checker.job.description']), { target: { value: 'Wir suchen Java und Spring.' } })
}

describe('checker, launch mode', () => {
  it('no inputs, coming soon, example cleaned on one click, warmup once', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: false })
    expect(screen.queryByRole('textbox')).toBeNull()
    expect(document.querySelector('input[type=file]')).toBeNull()
    expect(screen.getByText(en['checker.comingSoon.title'])).toBeVisible()
    expect(api.ensureWarmup).not.toHaveBeenCalled()
    await user.click(screen.getAllByRole('button', { name: en['hero.tryExample'] })[0])
    expect(screen.getByTestId('preview')).toHaveTextContent('# [NAME]')
    expect(screen.getByTestId('preview')).not.toHaveTextContent('Erika')
    for (const k of ['name', 'email', 'phone', 'address']) expect(screen.getByTestId(`removed-${k}`)).toHaveTextContent('1')
    expect(screen.queryByTestId('removed-link')).toBeNull()
    expect(screen.getByRole('button', { name: en['checker.showExample'] })).toBeEnabled()
    expect(api.ensureWarmup).toHaveBeenCalledTimes(1)
  })

  it('"Run it live" uses up the consent: back on the saved answer, the box is unticked', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: false })
    await user.click(screen.getByRole('button', { name: en['checker.loadExample'] }))
    await user.click(screen.getByRole('button', { name: en['checker.showExample'] }))
    await user.click(await screen.findByRole('checkbox', { name: en['checker.consent'] }, { timeout: 4000 }))
    api.postMatch.mockResolvedValueOnce({ ok: true, answer: EXAMPLE.savedAnswer })
    await user.click(screen.getByRole('button', { name: en['result.runLive'] }))
    await screen.findByTestId('result')
    await user.click(screen.getByRole('button', { name: en['checker.showExample'] }))
    expect(await screen.findByRole('checkbox', { name: en['checker.consent'] }, { timeout: 4000 })).not.toBeChecked()
    expect(screen.getByRole('button', { name: en['result.runLive'] })).toBeDisabled()
  }, 15_000)

  it('the checker has its own "Load the example" button', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: false })
    await user.click(screen.getByRole('button', { name: en['checker.loadExample'] }))
    expect(screen.getByTestId('preview')).toHaveTextContent('# [NAME]')
  })
})

describe('checker, own-CV mode', () => {
  it('warms up on mount', () => {
    renderApp({ ownCv: true })
    expect(api.ensureWarmup).toHaveBeenCalledTimes(1)
  })

  it('paste, review, edit, consent, check', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    const preview = screen.getByTestId('preview')
    expect(preview).toHaveValue('[NAME]\n\nJava Developer, 5 Jahre Erfahrung mit Spring Boot.')
    fireEvent.change(preview, { target: { value: 'Java Developer, edited.' } })
    const check = screen.getByRole('button', { name: en['checker.check'] })
    expect(check).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    expect(check).toBeEnabled()
    await user.click(check)
    expect(api.postMatch).toHaveBeenCalledWith(
      { cv_text: 'Java Developer, edited.', job_title: 'Java Entwickler (m/w/d)', job_description: 'Wir suchen Java und Spring.' },
      expect.any(AbortSignal),
    )
  })

  it('an error keeps the own text and does not offer to swap in the example', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    api.postMatch.mockResolvedValueOnce({ ok: false, status: 429, code: 'limit_ip', message: 'x', retryAfterS: 3600 })
    await user.click(screen.getByRole('button', { name: en['checker.check'] }))
    const card = await screen.findByTestId('error-card')
    expect(within(card).queryByRole('button', { name: en['checker.showExample'] })).toBeNull()
    expect(screen.getByLabelText(en['checker.cv.label'])).toHaveValue(cvText)
  })

  it('changing the CV after review clears preview and consent', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    fireEvent.change(screen.getByLabelText(en['checker.cv.label']), { target: { value: cvText + ' more' } })
    expect(screen.queryByTestId('preview')).toBeNull()
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    expect(screen.getByRole('checkbox', { name: OWN_CONSENT })).not.toBeChecked()
  })

  it('consent is used up by an answer: the box is unticked again and a new check needs a new tick', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    api.postMatch.mockResolvedValueOnce({ ok: true, answer: EXAMPLE.savedAnswer })
    await user.click(screen.getByRole('button', { name: en['checker.check'] }))
    await screen.findByTestId('result')
    expect(screen.getByRole('checkbox', { name: OWN_CONSENT })).not.toBeChecked()
    expect(screen.getByRole('button', { name: en['checker.check'] })).toBeDisabled()
  })

  it('after an error the consent stays, so "Try again" sends the same text', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    api.postMatch.mockResolvedValueOnce({ ok: false, status: 502, code: 'bad_answer', message: 'x', retryAfterS: null })
    await user.click(screen.getByRole('button', { name: en['checker.check'] }))
    await user.click(await screen.findByRole('button', { name: en['error.tryAgain'] }))
    expect(api.postMatch).toHaveBeenCalledTimes(2)
  })

  it('editing the CV, the title, the ad or the preview clears an old result', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    const run = async () => {
      await user.click(screen.getByRole('button', { name: en['checker.review'] }))
      await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
      api.postMatch.mockResolvedValueOnce({ ok: true, answer: EXAMPLE.savedAnswer })
      await user.click(screen.getByRole('button', { name: en['checker.check'] }))
      await screen.findByTestId('result')
    }
    await fillOwn(user)
    await run()
    fireEvent.change(screen.getByTestId('preview'), { target: { value: 'Java Developer, edited.' } })
    expect(screen.queryByTestId('result')).toBeNull()
    for (const label of ['checker.cv.label', 'checker.job.title', 'checker.job.description'] as const) {
      await run()
      fireEvent.change(screen.getByLabelText(en[label]), { target: { value: `edited ${label}` } })
      expect(screen.queryByTestId('result')).toBeNull()
    }
  })

  it('an error card goes away when the text is edited', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    api.postMatch.mockResolvedValueOnce({ ok: false, status: 413, code: 'too_long', message: 'x', retryAfterS: null })
    await user.click(screen.getByRole('button', { name: en['checker.check'] }))
    await screen.findByTestId('error-card')
    fireEvent.change(screen.getByTestId('preview'), { target: { value: 'Shorter.' } })
    expect(screen.queryByTestId('error-card')).toBeNull()
  })

  it('while a check runs, the texts are locked and "Try an example" does not swap them', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user)
    await user.click(screen.getByRole('button', { name: en['checker.review'] }))
    await user.click(screen.getByRole('checkbox', { name: OWN_CONSENT }))
    await user.click(screen.getByRole('button', { name: en['checker.check'] }))
    for (const label of ['checker.cv.label', 'checker.job.title', 'checker.job.description'] as const) {
      expect(screen.getByLabelText(en[label])).toHaveAttribute('readonly')
    }
    expect(screen.getByTestId('preview')).toHaveAttribute('readonly')
    expect(screen.getByRole('button', { name: en['checker.loadExample'] })).toBeDisabled()
    expect(screen.getByRole('button', { name: en['checker.review'] })).toBeDisabled()
    await user.click(screen.getAllByRole('button', { name: en['hero.tryExample'] })[0])
    expect(screen.getByLabelText(en['checker.cv.label'])).toHaveValue(cvText)
    expect(screen.getByTestId('preview')).toHaveValue('[NAME]\n\nJava Developer, 5 Jahre Erfahrung mit Spring Boot.')
  })

  it('over a limit: counter red, review and check disabled', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: true })
    await fillOwn(user, 'a'.repeat(15001))
    expect(screen.getByTestId('count-cv')).toHaveAttribute('data-over', 'true')
    expect(screen.getByRole('button', { name: en['checker.review'] })).toBeDisabled()
  })
})

describe('consent box: only your own CV', () => {
  const DICT = { en, de, ar } as const
  const OWN = {
    en: 'I am checking my own CV.',
    de: 'Ich prüfe meinen eigenen Lebenslauf.',
    ar: 'أفحص سيرتي الذاتية الخاصة بي.',
  } as const

  it.each(['en', 'de', 'ar'] as const)('own CV (%s): the box says it is the visitor\'s own CV, then the consent', async (lang) => {
    const user = userEvent.setup()
    const d = DICT[lang]
    renderApp({ ownCv: true, lang })
    fireEvent.change(await screen.findByLabelText(d['checker.cv.label']), { target: { value: cvText } })
    fireEvent.change(screen.getByLabelText(d['checker.job.title']), { target: { value: 'Java Entwickler (m/w/d)' } })
    fireEvent.change(screen.getByLabelText(d['checker.job.description']), { target: { value: 'Wir suchen Java und Spring.' } })
    await user.click(screen.getByRole('button', { name: d['checker.review'] }))
    expect(screen.getByRole('checkbox')).toHaveAccessibleName(`${OWN[lang]} ${d['checker.consent']}`)
  })

  it('"Run it live" sends the made-up example, so its box does not say "my own CV"', async () => {
    const user = userEvent.setup()
    renderApp({ ownCv: false })
    await user.click(screen.getByRole('button', { name: en['checker.loadExample'] }))
    await user.click(screen.getByRole('button', { name: en['checker.showExample'] }))
    expect(await screen.findByRole('checkbox', {}, { timeout: 4000 })).toHaveAccessibleName(en['checker.consent'])
  }, 10_000)
})
