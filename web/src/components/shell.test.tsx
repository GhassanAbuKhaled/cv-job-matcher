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
    for (const s of ['HMAC-SHA-256', 'GitHub Pages', 'Frankfurt', 'Modal']) expect(short).toHaveTextContent(s)
    expect(short).toHaveTextContent(en['privacy.short.text.body'])
    expect(short).not.toHaveTextContent(en['privacy.full.basis.title'])
    unmount()
    renderWithProviders(<PrivacyDialog open onClose={() => {}} full />)
    const full = screen.getByRole('dialog')
    expect(full).toHaveTextContent(en['privacy.full.what.title'])
    expect(full).toHaveTextContent('Art. 6')
    expect(full).not.toHaveTextContent(en['privacy.short.text.body'])
    expect(full).toHaveTextContent(en['privacy.short.example.body'])
    expect(full).toHaveTextContent('When this page opens')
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
