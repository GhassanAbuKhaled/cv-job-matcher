import { Globe, Lock, ShieldCheck } from 'lucide-react'
import { Fragment } from 'react'
import { formatNumber } from '../../i18n/format'
import { useI18n } from '../../i18n/I18nProvider'
import type { RemovedCounts } from '../../lib/redact'

export function ComingSoon({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <div data-testid="coming-soon" className={`flex gap-4 rounded-2xl border border-dashed border-line ${compact ? 'p-4' : 'p-6'}`}>
      <span className="grid size-10 shrink-0 place-items-center rounded-full bg-surface-2 text-muted">
        <Lock className="size-5" aria-hidden />
      </span>
      <div>
        <p className="font-semibold">{t('checker.comingSoon.title')}</p>
        <p className="mt-1 text-sm text-muted">{t('checker.comingSoon.body')}</p>
      </div>
    </div>
  )
}

const KEYS: (keyof RemovedCounts)[] = ['name', 'email', 'phone', 'address', 'link', 'birthdate']

export function RemovedChips({ removed }: { removed: RemovedCounts }) {
  const { t, lang } = useI18n()
  const found = KEYS.filter((k) => removed[k] > 0)
  return (
    <div className="flex flex-wrap items-center gap-2">
      <span className="flex items-center gap-1.5 text-sm font-medium">
        <ShieldCheck className="size-4 text-good" aria-hidden />
        {t('checker.removed.title')}
      </span>
      {found.length === 0 && <span className="text-sm text-muted">{t('checker.removed.none')}</span>}
      {found.map((k) => (
        <span key={k} data-testid={`removed-${k}`} className="inline-flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-0.5 text-sm">
          <span className="line-through decoration-1 opacity-80">{t(`removed.${k}`)}</span>
          <span className="rounded-full bg-surface-2 px-1.5 text-xs font-semibold tabular-nums">{formatNumber(removed[k], lang)}</span>
        </span>
      ))}
    </div>
  )
}

export function CharCounter({ n, max, testId }: { n: number; max: number; testId: string }) {
  const { t, lang } = useI18n()
  const over = n > max
  return (
    <span data-testid={testId} data-over={over} className={`text-xs tabular-nums ${over ? 'font-semibold text-bad' : 'text-muted'}`}>
      {t('checker.count', { n: formatNumber(n, lang), max: formatNumber(max, lang) })}
      {over && ` · ${t('checker.tooLong')}`}
    </span>
  )
}

/** `own`: the visitor's own CV (not the made-up example of "Run it live"), so the box also says so. */
export function ConsentBox({ checked, onChange, own = false }: { checked: boolean; onChange: (b: boolean) => void; own?: boolean }) {
  const { t } = useI18n()
  return (
    <div className="space-y-2">
      <label className="flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-surface p-4 text-sm leading-relaxed has-[:checked]:border-accent">
        <input
          type="checkbox"
          checked={checked}
          onChange={(e) => onChange(e.target.checked)}
          className="mt-0.5 size-4 shrink-0 accent-[var(--accent)]"
        />
        <span>{own ? `${t('checker.consentOwn')} ${t('checker.consent')}` : t('checker.consent')}</span>
      </label>
      <p className="flex items-center gap-1.5 text-xs text-muted">
        <Globe className="size-3.5" aria-hidden />
        {t('checker.regionNote')}
      </p>
    </div>
  )
}

/** The CV as it will be sent, with [NAME] marked. */
export function CleanText({ text, testId }: { text: string; testId?: string }) {
  const parts = text.split('[NAME]')
  return (
    <pre
      data-testid={testId}
      dir="auto"
      className="max-h-[26rem] overflow-auto whitespace-pre-wrap break-words rounded-xl bg-surface-2/70 p-4 font-sans text-sm leading-relaxed"
    >
      {parts.map((p, i) => (
        <Fragment key={i}>
          {i > 0 && <mark className="rounded bg-accent/15 px-0.5 font-semibold text-accent">[NAME]</mark>}
          {p}
        </Fragment>
      ))}
    </pre>
  )
}
