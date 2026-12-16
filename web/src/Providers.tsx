import { MotionConfig } from 'framer-motion'
import type { ReactNode } from 'react'
import { I18nProvider, type Lang } from './i18n/I18nProvider'
import { ThemeProvider } from './theme/ThemeProvider'

export function Providers({ children, lang }: { children: ReactNode; lang?: Lang }) {
  return (
    <ThemeProvider>
      <I18nProvider initial={lang}>
        <MotionConfig reducedMotion="user">{children}</MotionConfig>
      </I18nProvider>
    </ThemeProvider>
  )
}
