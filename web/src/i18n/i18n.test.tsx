import { act, render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { ar } from './ar'
import { de } from './de'
import { en, type Dict } from './en'
import { formatNumber } from './format'
import { detectLang, I18nProvider, useI18n } from './I18nProvider'

describe('languages', () => {
  it('detectLang', () => {
    expect(detectLang('ar', 'de-DE')).toBe('ar')
    expect(detectLang(null, 'de-AT')).toBe('de')
    expect(detectLang(null, 'ar-EG')).toBe('ar')
    expect(detectLang(null, 'fr-FR')).toBe('en')
    expect(detectLang('xx', 'en')).toBe('en')
  })

  it('same keys in all languages, none empty', () => {
    for (const d of [de, ar]) expect(Object.keys(d).sort()).toEqual(Object.keys(en).sort())
    for (const d of [en, de, ar]) expect(Object.values(d).every((v) => v.trim() !== '')).toBe(true)
  })

  it('placeholders survive translation', () => {
    const ph = (s: string) => (s.match(/\{\w+\}/g) ?? []).sort()
    for (const k of Object.keys(en) as (keyof Dict)[]) {
      expect(ph(de[k]), `de ${k}`).toEqual(ph(en[k]))
      expect(ph(ar[k]), `ar ${k}`).toEqual(ph(en[k]))
    }
  })

  it('setLang("ar") sets <html lang dir> and stores it', () => {
    function Probe() {
      const { t, setLang, dir } = useI18n()
      return (
        <button onClick={() => setLang('ar')} data-dir={dir}>
          {t('nav.about')}
        </button>
      )
    }
    render(
      <I18nProvider>
        <Probe />
      </I18nProvider>,
    )
    act(() => screen.getByRole('button').click())
    expect(document.documentElement.dir).toBe('rtl')
    expect(document.documentElement.lang).toBe('ar')
    expect(localStorage.getItem('lang')).toBe('ar')
    expect(screen.getByRole('button')).toHaveTextContent(ar['nav.about'])
  })

  it('t fills placeholders', () => {
    function Probe() {
      const { t } = useI18n()
      return <p>{t('loading.elapsed', { s: 12 })}</p>
    }
    render(
      <I18nProvider initial="en">
        <Probe />
      </I18nProvider>,
    )
    expect(screen.getByText(en['loading.elapsed'].replace('{s}', '12'))).toBeInTheDocument()
  })

  it('formatNumber', () => {
    expect(formatNumber(3, 'de', 1)).toBe('3,0')
    expect(formatNumber(92.3, 'ar', 1)).toBe('92.3')
    expect(formatNumber(6000, 'en')).toBe('6,000')
  })
})
