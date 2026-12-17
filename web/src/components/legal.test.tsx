import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { impressumMissing, type Impressum } from '../content/impressum'
import { ar } from '../i18n/ar'
import { de } from '../i18n/de'
import { en } from '../i18n/en'
import { renderWithProviders } from '../test/utils'
import { Footer } from './Footer'
import { PrivacyDialog } from './PrivacyDialog'

const filled: Impressum = { name: 'Erika Mustermann', street: 'Musterstraße 1', city: '80331 München', email: 'erika@example.com' }
const empty: Impressum = { name: '', street: '', city: '', email: '' }

describe('Impressum', () => {
  it('lists the fields still to fill in', () => {
    expect(impressumMissing(empty)).toEqual(['name', 'street', 'city', 'email'])
    expect(impressumMissing({ ...filled, street: '  ' })).toEqual(['street'])
    expect(impressumMissing(filled)).toEqual([])
  })

  it('no Impressum link while a field is empty', () => {
    renderWithProviders(<Footer ownCv={false} impressum={{ ...filled, city: '' }} />)
    expect(screen.queryByRole('button', { name: en['footer.impressum'] })).toBeNull()
  })

  it('German page: the German Impressum with every field and a mailto link', async () => {
    renderWithProviders(<Footer ownCv={false} impressum={filled} />, { lang: 'de' })
    await userEvent.click(screen.getByRole('button', { name: de['footer.impressum'] }))
    const d = screen.getByRole('dialog', { name: 'Impressum' })
    for (const s of ['Angaben gemäß § 5 DDG', filled.name, filled.street, filled.city]) expect(d).toHaveTextContent(s)
    expect(within(d).getByRole('link', { name: filled.email })).toHaveAttribute('href', `mailto:${filled.email}`)
  })

  it('English and Arabic pages: the English Impressum', async () => {
    for (const lang of ['en', 'ar'] as const) {
      const { unmount } = renderWithProviders(<Footer ownCv={false} impressum={filled} />, { lang })
      await userEvent.click(screen.getByRole('button', { name: lang === 'en' ? en['footer.impressum'] : 'البيانات القانونية' }))
      const d = screen.getByRole('dialog', { name: 'Legal notice (Impressum)' })
      expect(d).toHaveTextContent('Information according to § 5 DDG')
      expect(d).toHaveTextContent(filled.street)
      expect(d.querySelector('address')?.closest('[lang]')).toHaveAttribute('lang', 'en')
      unmount()
    }
  })

  it('the Impressum email is not in the page before the Impressum is opened', () => {
    renderWithProviders(<Footer ownCv={false} impressum={filled} />)
    expect(document.body.innerHTML).not.toContain(filled.email)
  })
})

// Own CVs are on without an Impressum or postal address (decision 2026-12-17, doc 16):
// the full notice names the controller and gives the page's email link as the contact.
describe('full privacy notice: the controller', () => {
  it.each([
    ['en', en, 'Ghassan Abu Khaled. Contact: Send an email'],
    ['de', de, 'Ghassan Abu Khaled. Kontakt: E-Mail schreiben'],
    ['ar', ar, 'غسان أبو خالد. للتواصل: أرسل بريدًا إلكترونيًا'],
  ] as const)('%s: the name and the email link, no address placeholder', (lang, dict, line) => {
    renderWithProviders(<PrivacyDialog open onClose={() => {}} full />, { lang })
    const who = screen.getByRole('heading', { name: dict['privacy.who.title'] }).closest('section')!
    expect(who.querySelector('p')?.textContent).toBe(line)
    expect(within(who).getByRole('link', { name: dict['privacy.emailLink'] })).toHaveAttribute('href', '#contact')
  })
})
