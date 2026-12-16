import { CircleCheck, CircleDot, CircleX } from 'lucide-react'
import { useI18n } from '../../i18n/I18nProvider'
import type { Fit } from '../../lib/types'

const ICON = { good: CircleCheck, medium: CircleDot, bad: CircleX }

/** good = green, medium = amber, bad = red; always with the words, never colour alone. */
export function FitBadge({ fit, className = '' }: { fit: Fit; className?: string }) {
  const { t } = useI18n()
  const Icon = ICON[fit]
  return (
    <span
      data-testid="fit-badge"
      data-fit={fit}
      className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-semibold ${className}`}
      style={{ color: `var(--${fit})`, background: `var(--${fit}-soft)` }}
    >
      <Icon className="size-4" aria-hidden />
      {t(`result.fit.${fit}`)}
    </span>
  )
}
