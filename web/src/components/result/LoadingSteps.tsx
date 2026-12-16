import { Check, LoaderCircle } from 'lucide-react'
import type { LoadingState } from '../../hooks/useMatch'
import { useNow } from '../../hooks/useNow'
import { formatNumber } from '../../i18n/format'
import { useI18n } from '../../i18n/I18nProvider'
import { loadingView, SAVED_STEPS_MS, type LoadingView } from '../../lib/loading'
import { Button } from '../ui/Button'

const STEPS = ['loading.step.wake', 'loading.step.read', 'loading.step.compare'] as const

function savedView(elapsed: number): LoadingView {
  const active = elapsed < SAVED_STEPS_MS[0] ? 0 : elapsed < SAVED_STEPS_MS[1] ? 1 : 2
  return { active, wakeProgress: Math.min(1, elapsed / SAVED_STEPS_MS[0]), slowHint: false, showElapsed: false }
}

/** Three steps that follow the clock and the warmup (the page cannot see inside the request). */
export function LoadingSteps({ state, onCancel }: { state: LoadingState; onCancel: () => void }) {
  const { t, lang } = useI18n()
  const now = useNow(250, true)
  const live = state.mode === 'live'
  const view = live ? loadingView({ now, ...state }) : savedView(now - state.startedAt)
  const waking = live && view.active === 0
  const seconds = Math.max(0, Math.floor((now - state.startedAt) / 1000))

  return (
    <div data-testid="loading" className="rounded-3xl border border-line bg-surface p-6 sm:p-8">
      {/* Only the active step (and the slow hint) is announced: the seconds would be read out every second. */}
      <p role="status" className="sr-only">
        {t(STEPS[view.active])}
        {view.slowHint && ` ${t('loading.slow')}`}
      </p>
      <div className="flex items-center justify-between gap-4">
        <h3 tabIndex={-1} className="text-xl font-semibold">
          {t(live ? 'loading.title' : 'loading.savedTitle')}
        </h3>
        {view.showElapsed && (
          <span data-testid="elapsed" aria-hidden className="text-sm tabular-nums text-muted">
            {t('loading.elapsed', { s: formatNumber(seconds, lang) })}
          </span>
        )}
      </div>
      <ol className="mt-6 space-y-4">
        {STEPS.map((key, i) => {
          const s = i < view.active ? 'done' : i === view.active ? 'active' : 'todo'
          return (
            <li key={key} className="flex gap-3">
              <span
                aria-hidden
                className={`grid size-7 shrink-0 place-items-center rounded-full border transition-colors ${
                  s === 'done' ? 'border-good bg-good text-white' : s === 'active' ? 'border-accent text-accent' : 'border-line text-muted'
                }`}
              >
                {s === 'done' ? <Check className="size-4" /> : s === 'active' ? <LoaderCircle className="size-4 animate-spin" /> : <span className="text-xs">{formatNumber(i + 1, lang)}</span>}
              </span>
              <div className="min-w-0 flex-1 pt-0.5">
                <p data-testid="step" data-state={s} aria-current={s === 'active' ? 'step' : undefined} className={s === 'todo' ? 'text-muted' : 'font-medium'}>
                  {t(key)}
                </p>
                {i === 0 && waking && (
                  <div
                    role="progressbar"
                    aria-label={t(key)}
                    aria-valuemin={0}
                    aria-valuemax={100}
                    aria-valuenow={Math.round(view.wakeProgress * 100)}
                    className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2"
                  >
                    <div className="h-full rounded-full bg-accent transition-[width] duration-300" style={{ width: `${view.wakeProgress * 100}%` }} />
                  </div>
                )}
                {i === 2 && view.slowHint && <p className="mt-1 text-sm text-muted">{t('loading.slow')}</p>}
              </div>
            </li>
          )
        })}
      </ol>
      {live && (
        <Button variant="ghost" size="sm" className="mt-6" onClick={onCancel}>
          {t('loading.cancel')}
        </Button>
      )}
    </div>
  )
}
