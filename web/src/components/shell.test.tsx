import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { config } from '../config'
import { en } from '../i18n/en'
import { buildEmail } from '../lib/email'
import { renderWithProviders } from '../test/utils'
import { Footer } from './Footer'
import { Header } from './Header'
import { Hero } from './Hero'
import { PrivacyDialog } from './PrivacyDialog'
import { ScoreRing } from './result/ScoreRing'

describe('shell', () => {
  it('the email is not in the rendered HTML before a click', () => {
    renderWithProviders(<Footer ownCv={false} />)
    expect(document.body.innerHTML).not.toContain(buildEmail())
    expect(document.body.innerHTML).not.toMatch(/mailto:/)
  })

  it('the email link gets the mailto address on click', async () => {
    // Stop jsdom from trying to navigate to mailto: after our handler ran.
    const stop = (e: Event) => e.preventDefault()
    document.addEventListener('click', stop)
    renderWithProviders(<Footer ownCv={false} />)
    const link = screen.getByRole('link', { name: en['about.links.email'] })
    expect(link.getAttribute('href')).not.toMatch(/mailto/)
    await userEvent.click(link)
    expect(link).toHaveAttribute('href', `mailto:${buildEmail()}`)
    document.removeEventListener('click', stop)
  })

  it('header switches language and theme', async () => {
    document.documentElement.classList.remove('dark')
    renderWithProviders(<Header />)
    await userEvent.click(screen.getByRole('button', { name: 'عربي' }))
    expect(document.documentElement.dir).toBe('rtl')
    await userEvent.click(screen.getByRole('button', { name: 'EN' }))
    expect(document.documentElement.dir).toBe('ltr')
    await userEvent.click(screen.getByRole('button', { name: en['theme.toDark'] }))
    expect(document.documentElement.classList.contains('dark')).toBe(true)
  })

  it('the Arabic button reads "عربي": letters in logical order, isolated right to left', () => {
    for (const lang of ['en', 'ar'] as const) {
      const { unmount } = renderWithProviders(<Header />, { lang })
      const ar = screen.getByRole('button', { name: 'عربي' })
      // ع ر ب ي as stored; the browser lays them out right to left. A reversed string would read "يبرع".
      expect([...ar.textContent!].map((c) => c.codePointAt(0)!.toString(16))).toEqual(['639', '631', '628', '64a'])
      expect(ar).toHaveAttribute('lang', 'ar')
      expect(ar).toHaveAttribute('dir', 'rtl')
      expect(screen.getByRole('button', { name: 'EN' })).toHaveAttribute('dir', 'ltr')
      unmount()
    }
  })

  it('hero buttons call their handlers', async () => {
    const onTry = vi.fn()
    const onMine = vi.fn()
    renderWithProviders(<Hero onTryExample={onTry} onCheckMine={onMine} />)
    await userEvent.click(screen.getByRole('button', { name: en['hero.tryExample'] }))
    await userEvent.click(screen.getByRole('button', { name: en['hero.checkMine'] }))
    expect(onTry).toHaveBeenCalledTimes(1)
    expect(onMine).toHaveBeenCalledTimes(1)
  })

  it('privacy dialog: short notice by default, full when full=true', () => {
    const { unmount } = renderWithProviders(<PrivacyDialog open onClose={() => {}} full={false} />)
    const short = screen.getByRole('dialog')
    for (const s of ['HMAC-SHA-256', 'GitHub Pages', 'Frankfurt', 'Modal', 'in the EU', '7 days', '1 day']) expect(short).toHaveTextContent(s)
    expect(short).toHaveTextContent(en['privacy.short.text.body'])
    expect(short).not.toHaveTextContent(en['privacy.full.where.title'])
    unmount()
    renderWithProviders(<PrivacyDialog open onClose={() => {}} full />)
    const full = screen.getByRole('dialog')
    expect(full).not.toHaveTextContent(en['privacy.short.text.body'])
    for (const s of [
      'When this page opens',
      'Frankfurt', // the function is pinned there
      'Dublin', // where Modal receives the texts
      'up to 7 days', // Modal keeps inputs and outputs (its "Data retention")
      'for 1 day', // Supabase's request log (Free plan)
      'Standard Contractual Clauses',
      'Art. 6(1)(a)',
      'Art. 6(1)(f)',
      'after an answer the box is empty again',
      'Art. 77',
    ]) expect(full).toHaveTextContent(s)
  })

  it('the full notice says the page is for applicants, not for choosing applicants (en, de, ar)', () => {
    const FOR = {
      en: 'This page is for applicants who check their own CV, not for choosing between applicants.',
      de: 'Diese Seite ist für Bewerberinnen und Bewerber, die ihren eigenen Lebenslauf prüfen, nicht für die Auswahl von Bewerberinnen und Bewerbern.',
      ar: 'هذه الصفحة للمتقدّمين إلى الوظائف الذين يفحصون سيرهم الذاتية، وليست لاختيار المتقدّمين أو المفاضلة بينهم.',
    } as const
    for (const lang of ['en', 'de', 'ar'] as const) {
      const { unmount } = renderWithProviders(<PrivacyDialog open onClose={() => {}} full />, { lang })
      expect(screen.getByRole('dialog')).toHaveTextContent(FOR[lang])
      unmount()
    }
  })

  it('no notice says that nothing is stored: Modal keeps requests for up to 7 days', () => {
    for (const lang of ['en', 'de', 'ar'] as const) {
      for (const full of [false, true]) {
        const { unmount } = renderWithProviders(<PrivacyDialog open onClose={() => {}} full={full} />, { lang })
        expect(screen.getByRole('dialog')).not.toHaveTextContent(/Neither stores|Neither Supabase nor Modal stores|nothing about you is stored|Keiner der beiden speichert|Weder Supabase noch Modal speichert|nichts über Sie gespeichert|لا يخزّن أيٌّ منهما|لا تخزّن Supabase ولا Modal|لا يُخزَّن شيء عنك/)
        unmount()
      }
    }
  })

  it('the privacy notice has its own email link: the open dialog covers the footer', async () => {
    const stop = (e: Event) => e.preventDefault()
    document.addEventListener('click', stop)
    for (const full of [false, true]) {
      const { unmount } = renderWithProviders(<PrivacyDialog open onClose={() => {}} full={full} />)
      const dialog = screen.getByRole('dialog')
      expect(dialog).not.toHaveTextContent(/bottom of this page/i)
      const links = within(dialog).getAllByRole('link', { name: en['privacy.emailLink'] })
      expect(links.length).toBeGreaterThanOrEqual(2) // who is responsible, your rights
      await userEvent.click(links[0])
      expect(links[0]).toHaveAttribute('href', `mailto:${buildEmail()}`)
      unmount()
    }
    document.removeEventListener('click', stop)
  })

  it('footer links and privacy button', async () => {
    renderWithProviders(<Footer ownCv={false} />)
    const gh = screen.getByRole('link', { name: /GitHub/ })
    expect(gh).toHaveAttribute('href', config.links.github)
    expect(gh).toHaveAttribute('target', '_blank')
    expect(gh).toHaveAttribute('rel', 'noopener noreferrer')
    expect(screen.getByRole('link', { name: /LinkedIn/ })).toHaveAttribute('href', config.links.linkedin)
    await userEvent.click(screen.getByRole('button', { name: en['footer.privacy'] }))
    expect(within(screen.getByRole('dialog')).getByText(en['privacy.title'])).toBeInTheDocument()
  })

  it('score ring shows the score with an accessible label', async () => {
    renderWithProviders(<ScoreRing score={86} fit="good" />)
    await act(async () => {})
    expect(screen.getByTestId('score')).toHaveTextContent('86')
    expect(screen.getByRole('img', { name: 'Score 86 of 100' })).toBeInTheDocument()
  })
})
