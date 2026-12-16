import { Menu, Moon, Sun, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { LANGS, useI18n, type Lang } from '../i18n/I18nProvider'
import { useTheme } from '../theme/ThemeProvider'
import { BrandMark } from './ui/BrandIcons'

// Each label in its own language and direction (dir isolates it), so "عربي" reads right to left
// in every browser, also inside the left-to-right English and German pages.
const LANG_LABEL: Record<Lang, string> = { en: 'EN', de: 'DE', ar: 'عربي' }
const LANG_DIR: Record<Lang, 'ltr' | 'rtl'> = { en: 'ltr', de: 'ltr', ar: 'rtl' }

export function Header() {
  const { t, lang, setLang } = useI18n()
  const { theme, toggle } = useTheme()
  const [open, setOpen] = useState(false)
  const [scrolled, setScrolled] = useState(false)

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8)
    onScroll()
    window.addEventListener('scroll', onScroll, { passive: true })
    return () => window.removeEventListener('scroll', onScroll)
  }, [])

  const links = [
    { href: '#try', label: t('nav.try') },
    { href: '#how', label: t('nav.how') },
    { href: '#about', label: t('nav.about') },
  ]

  return (
    <header
      className={`sticky top-0 z-40 border-b backdrop-blur-md transition-colors ${scrolled || open ? 'border-line bg-bg/80' : 'border-transparent bg-bg/40'}`}
    >
      <a href="#try" className="sr-only focus:not-sr-only focus:absolute focus:start-4 focus:top-3 focus:rounded-full focus:bg-accent focus:px-4 focus:py-2 focus:text-accent-fg">
        {t('meta.skip')}
      </a>
      <div className="mx-auto flex h-16 max-w-6xl items-center gap-3 px-5 sm:px-8">
        <a href="#top" className="flex shrink-0 items-center gap-2.5" onClick={() => setOpen(false)}>
          <BrandMark />
          <span className="whitespace-nowrap font-head text-lg font-semibold tracking-tight max-[359px]:sr-only" dir="ltr">
            {t('meta.brand')}
          </span>
          <span className="hidden text-sm text-muted lg:inline">{t('meta.by')}</span>
        </a>

        <nav aria-label={t('nav.menu')} className="ms-6 hidden items-center gap-1 md:flex">
          {links.map((l) => (
            <a key={l.href} href={l.href} className="rounded-full px-3 py-1.5 text-sm text-muted transition-colors hover:bg-surface-2 hover:text-ink">
              {l.label}
            </a>
          ))}
        </nav>

        <div className="ms-auto flex items-center gap-1.5 sm:gap-2">
          <div role="group" aria-label={t('lang.label')} className="flex rounded-full border border-line bg-surface p-0.5">
            {LANGS.map((l) => (
              <button
                key={l}
                type="button"
                lang={l}
                dir={LANG_DIR[l]}
                aria-pressed={lang === l}
                onClick={() => setLang(l)}
                className={`h-8 min-w-9 rounded-full px-2 text-xs font-semibold sm:min-w-10 sm:px-2.5 transition-colors ${lang === l ? 'bg-ink text-bg' : 'text-muted hover:text-ink'}`}
              >
                {LANG_LABEL[l]}
              </button>
            ))}
          </div>
          <button
            type="button"
            onClick={toggle}
            aria-label={theme === 'dark' ? t('theme.toLight') : t('theme.toDark')}
            title={theme === 'dark' ? t('theme.toLight') : t('theme.toDark')}
            className="grid size-9 place-items-center rounded-full border border-line bg-surface text-muted transition-colors hover:text-ink"
          >
            {theme === 'dark' ? <Sun className="size-4" aria-hidden /> : <Moon className="size-4" aria-hidden />}
          </button>
          <button
            type="button"
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? t('nav.close') : t('nav.menu')}
            className="grid size-9 place-items-center rounded-full border border-line bg-surface text-muted md:hidden"
          >
            {open ? <X className="size-4" aria-hidden /> : <Menu className="size-4" aria-hidden />}
          </button>
        </div>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label={t('nav.menu')} className="border-t border-line px-5 py-3 md:hidden">
          {links.map((l) => (
            <a key={l.href} href={l.href} onClick={() => setOpen(false)} className="block rounded-xl px-3 py-3 text-base hover:bg-surface-2">
              {l.label}
            </a>
          ))}
        </nav>
      )}
    </header>
  )
}
