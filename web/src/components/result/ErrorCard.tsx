import { CircleAlert, RotateCcw, Sparkles } from 'lucide-react'
import { useI18n } from '../../i18n/I18nProvider'
import { errorKey, isRetryable } from '../../lib/errors'
import { Button } from '../ui/Button'

export function ErrorCard({
  code,
  message,
  onRetry,
  onShowExample,
}: {
  code: string
  message: string
  retryAfterS: number | null
  onRetry: () => void
  onShowExample?: () => void
}) {
  const { t } = useI18n()
  const key = errorKey(code)
  const text = key ? t(key) : message.trim() || t('error.generic')
  const retry = isRetryable(code)
  return (
    <div data-testid="error-card" className="rounded-3xl border border-line bg-surface p-6 sm:p-8">
      <div className="flex gap-4">
        <span className="grid size-10 shrink-0 place-items-center rounded-full bg-medium-soft text-medium">
          <CircleAlert className="size-5" aria-hidden />
        </span>
        <div className="min-w-0">
          <h3 tabIndex={-1} className="text-xl font-semibold">{t('error.title')}</h3>
          <p role="alert" className="mt-1 text-muted">
            {text}
          </p>
          {!retry && onShowExample && <p className="mt-1 text-sm text-muted">{t('error.exampleStillWorks')}</p>}
          <div className="mt-5 flex flex-wrap gap-3">
            {retry && (
              <Button onClick={onRetry}>
                <RotateCcw className="size-4" aria-hidden />
                {t('error.tryAgain')}
              </Button>
            )}
            {onShowExample && (
              <Button variant={retry ? 'ghost' : 'primary'} onClick={onShowExample}>
                <Sparkles className="size-4" aria-hidden />
                {t('checker.showExample')}
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
