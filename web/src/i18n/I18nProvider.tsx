import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { ar } from './ar'
import { de } from './de'
import { en, type Dict } from './en'

export type Lang = 'en' | 'de' | 'ar'
export const LANGS: Lang[] = ['en', 'de', 'ar']
const DICTS: Record<Lang, Dict> = { en, de, ar }

export function detectLang(stored: string | null, navLang: string): Lang {
  if (stored === 'en' || stored === 'de' || stored === 'ar') return stored
  const base = navLang.toLowerCase().slice(0, 2)
  return base === 'de' || base === 'ar' ? base : 'en'
}

interface I18n {
  lang: Lang
  setLang(l: Lang): void
  t(key: keyof Dict, vars?: Record<string, string | number>): string
  dir: 'ltr' | 'rtl'
}

const Ctx = createContext<I18n | null>(null)

const readStored = () => {
  try {
    return localStorage.getItem('lang')
  } catch {
    return null
  }
}

let arabicFont: Promise<unknown> | null = null
const loadArabicFont = () =>
  (arabicFont ??= Promise.all([
    import('@fontsource/ibm-plex-sans-arabic/400.css'),
    import('@fontsource/ibm-plex-sans-arabic/500.css'),
    import('@fontsource/ibm-plex-sans-arabic/600.css'),
  ]).catch(() => null))

export function I18nProvider({ children, initial }: { children: ReactNode; initial?: Lang }) {
  const [lang, setLangState] = useState<Lang>(() => initial ?? detectLang(readStored(), navigator.language ?? 'en'))
  const dir = lang === 'ar' ? 'rtl' : 'ltr'

  useEffect(() => {
    document.documentElement.lang = lang
    document.documentElement.dir = dir
    if (lang === 'ar') void loadArabicFont()
  }, [lang, dir])

  const setLang = useCallback((l: Lang) => {
    setLangState(l)
    try {
      localStorage.setItem('lang', l)
    } catch {
      /* private mode: the choice just isn't kept */
    }
  }, [])

  const t = useCallback(
    (key: keyof Dict, vars?: Record<string, string | number>) => {
      let s = DICTS[lang][key] ?? en[key]
      if (vars) for (const [k, v] of Object.entries(vars)) s = s.replaceAll(`{${k}}`, String(v))
      return s
    },
    [lang],
  )

  const value = useMemo(() => ({ lang, setLang, t, dir }) as I18n, [lang, setLang, t, dir])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useI18n(): I18n {
  const v = useContext(Ctx)
  if (!v) throw new Error('useI18n outside I18nProvider')
  return v
}
