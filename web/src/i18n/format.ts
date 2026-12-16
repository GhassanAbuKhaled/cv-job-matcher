import type { Lang } from './I18nProvider'

// Latin digits in every language, so numbers match the model's English sentences.
const locale = (lang: Lang) => `${lang}-u-nu-latn`

export function formatNumber(n: number, lang: Lang, digits?: number): string {
  const opts = digits === undefined ? {} : { minimumFractionDigits: digits, maximumFractionDigits: digits }
  return new Intl.NumberFormat(locale(lang), opts).format(n)
}

export function formatUsd(n: number, lang: Lang, digits = 0): string {
  return new Intl.NumberFormat(locale(lang), {
    style: 'currency',
    currency: 'USD',
    currencyDisplay: 'narrowSymbol',
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(n)
}
