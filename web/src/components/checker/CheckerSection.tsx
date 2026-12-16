import { ClipboardCheck, FileSearch, Play, Sparkles } from 'lucide-react'
import { lazy, Suspense, useEffect, useRef } from 'react'
import type { Checker } from '../../hooks/useChecker'
import { useI18n } from '../../i18n/I18nProvider'
import { formatNumber } from '../../i18n/format'
import { LIMITS } from '../../lib/limits'
import { ErrorCard } from '../result/ErrorCard'
import { LoadingSteps } from '../result/LoadingSteps'
import { ResultView } from '../result/ResultView'
import { Button } from '../ui/Button'
import { Section } from '../ui/Section'
import { CleanText, ComingSoon, ConsentBox, RemovedChips } from './parts'

// The own-CV forms (and with them pdf.js) load only when own CVs are switched on (VITE_OWN_CV).
const OwnInput = lazy(() => import('./OwnInput').then((m) => ({ default: m.OwnInput })))

export function CheckerSection({ checker }: { checker: Checker }) {
  const { t } = useI18n()
  return (
    <Section
      id="try"
      title={t('checker.title')}
      lead={checker.ownCv ? t('checker.lead.own') : t('checker.lead.launch')}
      className="border-y border-line bg-surface-2/40"
    >
      <div className="space-y-6">
        {checker.ownCv ? (
          <Suspense fallback={<div className="h-96 animate-pulse rounded-2xl bg-surface-2" />}>
            <OwnInput checker={checker} />
          </Suspense>
        ) : !checker.preview && <ExampleStart checker={checker} />}
        {checker.preview && <PreviewPanel checker={checker} />}
        {!checker.ownCv && checker.preview && <ComingSoon compact />}
        <MatchOutput checker={checker} />
      </div>
    </Section>
  )
}

function ExampleStart({ checker }: { checker: Checker }) {
  const { t } = useI18n()
  return (
    <div className="grid gap-5 md:grid-cols-2">
      <div className="flex flex-col justify-between gap-6 rounded-2xl border border-line bg-surface p-6">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-accent/10 px-2.5 py-0.5 text-sm font-medium text-accent">
            <Sparkles className="size-4" aria-hidden />
            {t('checker.example.badge')}
          </span>
          <p className="mt-3 text-muted">{t('checker.example.note')}</p>
        </div>
        <Button size="lg" className="self-start" onClick={checker.loadExample}>
          <FileSearch className="size-5" aria-hidden />
          {t('checker.loadExample')}
        </Button>
      </div>
      <ComingSoon />
    </div>
  )
}

function PreviewPanel({ checker }: { checker: Checker }) {
  const { t, lang } = useI18n()
  const { preview, previewText, ownCv } = checker
  if (!preview) return null
  const loading = checker.match.state.kind === 'loading'
  return (
    <div className="rounded-3xl border border-line bg-surface p-5 sm:p-7">
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h3 className="text-xl font-semibold">{t('checker.preview.title')}</h3>
        {checker.isExample && (
          <span className="inline-flex items-center gap-1.5 rounded-full bg-accent/10 px-2.5 py-0.5 text-sm font-medium text-accent">
            <Sparkles className="size-4" aria-hidden />
            {t('checker.example.badge')}
          </span>
        )}
      </div>
      <p className="mt-1 text-sm text-muted">{t('checker.preview.lead')}</p>
      <div className="mt-4">
        <RemovedChips removed={preview.removed} />
      </div>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <div className="min-w-0">
          <p className="mb-2 text-sm font-semibold">{t('checker.preview.cv')}</p>
          {ownCv ? (
            <>
              <textarea
                data-testid="preview"
                aria-label={t('checker.preview.title')}
                dir="auto"
                value={previewText}
                readOnly={loading}
                onChange={(e) => checker.setPreviewText(e.target.value)}
                className="h-[26rem] w-full resize-y rounded-xl border border-line bg-surface-2/70 p-4 text-sm leading-relaxed read-only:text-muted"
              />
              <p className="mt-2 text-xs text-muted">{t('checker.preview.editHint')}</p>
            </>
          ) : (
            <CleanText text={previewText} testId="preview" />
          )}
        </div>
        <div className="min-w-0">
          <p className="mb-2 text-sm font-semibold">{t('checker.preview.job')}</p>
          <div className="rounded-xl bg-surface-2/70 p-4">
            <p dir="auto" className="font-semibold">
              {checker.jobTitle}
            </p>
            <pre dir="auto" className="mt-2 max-h-[22rem] overflow-auto whitespace-pre-wrap break-words font-sans text-sm leading-relaxed text-muted">
              {checker.jobDescription}
            </pre>
          </div>
        </div>
      </div>

      {checker.over.includes('total') && (
        <p className="mt-4 text-sm font-medium text-bad">{t('checker.overTotal', { max: formatNumber(LIMITS.total, lang) })}</p>
      )}

      <div className="mt-6 flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between">
        {ownCv && !checker.isExample ? (
          <div className="max-w-2xl flex-1">
            <ConsentBox own checked={checker.consent} onChange={checker.setConsent} />
          </div>
        ) : (
          <span />
        )}
        <Button size="lg" disabled={!checker.canCheck || loading} onClick={checker.check}>
          <ClipboardCheck className="size-5" aria-hidden />
          {checker.isExample ? t('checker.showExample') : t('checker.check')}
        </Button>
      </div>
    </div>
  )
}

/** Loading, result or error under the checker; scrolled into view when it appears. */
function MatchOutput({ checker }: { checker: Checker }) {
  const { t } = useI18n()
  const { state, cancel } = checker.match
  const ref = useRef<HTMLDivElement>(null)
  const kind = state.kind

  useEffect(() => {
    if (kind === 'idle') return
    ref.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    // The clicked button unmounts (Run it live) or the answer replaces the steps: keep keyboard focus in the output.
    ref.current?.querySelector<HTMLElement>('h3')?.focus({ preventScroll: true })
  }, [kind])

  if (kind === 'idle') return null
  return (
    <div ref={ref} className="scroll-mt-24 [&_h3]:outline-none">
      {state.kind === 'loading' && <LoadingSteps state={state} onCancel={cancel} />}
      {state.kind === 'result' && (
        <ResultView
          answer={state.answer}
          saved={state.saved}
          runLive={
            state.saved && checker.isExample ? (
              <div className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between">
                <div className="max-w-2xl flex-1">
                  <ConsentBox checked={checker.consent} onChange={checker.setConsent} />
                </div>
                <Button disabled={!checker.canRunLive} onClick={checker.runLive}>
                  <Play className="size-4" aria-hidden />
                  {t('result.runLive')}
                </Button>
              </div>
            ) : undefined
          }
        />
      )}
      {state.kind === 'error' && (
        <ErrorCard code={state.code} message={state.message} retryAfterS={state.retryAfterS} onRetry={checker.retry}
          // Loading the example would replace the visitor's own text, so it is offered only for the example.
          onShowExample={checker.isExample ? checker.showExampleResult : undefined}
        />
      )}
    </div>
  )
}
