import { CircleCheck, CircleX } from 'lucide-react'
import { useI18n } from '../../i18n/I18nProvider'
import type { LangCheck } from '../../lib/types'

export function LanguageCard({ which, check }: { which: 'german' | 'english'; check: LangCheck }) {
  const { t } = useI18n()
  const Icon = check.ok ? CircleCheck : CircleX
  return (
    <div data-testid={`lang-${which}`} className="rounded-2xl border border-line bg-surface p-5">
      <div className="flex items-center justify-between gap-3">
        <h4 className="font-sans font-semibold">{t(`result.${which}`)}</h4>
        <span className="inline-flex items-center gap-1 text-sm font-semibold" style={{ color: `var(--${check.ok ? 'good' : 'bad'})` }}>
          <Icon className="size-4" aria-hidden />
          {t(check.ok ? 'result.ok' : 'result.notOk')}
        </span>
      </div>
      <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
        <dt className="text-muted">{t('result.needed')}</dt>
        <dd dir="auto" lang="en" className="min-w-0 break-words">
          {check.needed}
        </dd>
        <dt className="text-muted">{t('result.youHave')}</dt>
        <dd dir="auto" lang="en" className="min-w-0 break-words">
          {check.cv_has}
        </dd>
      </dl>
    </div>
  )
}
