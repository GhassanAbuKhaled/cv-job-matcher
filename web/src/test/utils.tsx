import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import App from '../App'
import type { Lang } from '../i18n/I18nProvider'
import { Providers } from '../Providers'

export function renderWithProviders(ui: ReactElement, opts?: { lang?: Lang }) {
  return render(<Providers lang={opts?.lang ?? 'en'}>{ui}</Providers>)
}

export function renderApp(opts?: { ownCv?: boolean; lang?: Lang }) {
  return renderWithProviders(<App ownCv={opts?.ownCv ?? false} />, opts)
}
