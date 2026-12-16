import { FileSearch, FileUp, LoaderCircle } from 'lucide-react'
import { useState, type DragEvent } from 'react'
import type { Checker } from '../../hooks/useChecker'
import { formatNumber } from '../../i18n/format'
import { useI18n } from '../../i18n/I18nProvider'
import { LIMITS } from '../../lib/limits'
import { extractPdfText, PDF_MAX_BYTES } from '../../lib/pdf'
import { Button } from '../ui/Button'
import { CharCounter } from './parts'

const field = 'w-full rounded-xl border border-line bg-surface px-4 py-3 text-[0.95rem] placeholder:text-muted/70 read-only:bg-surface-2/60'

/** Own-CV mode only (VITE_OWN_CV=on): PDF drop or paste, job title and ad. */
export function OwnInput({ checker }: { checker: Checker }) {
  const { t, lang } = useI18n()
  const [drag, setDrag] = useState(false)
  const [pdf, setPdf] = useState<'idle' | 'reading' | 'empty' | 'error'>('idle')
  const total = checker.cvInput.length + checker.jobTitle.length + checker.jobDescription.length

  const locked = checker.loading // a check runs: the texts stay as sent
  const readFile = async (file: File | undefined) => {
    if (!file || locked) return
    if (!/\.pdf$/i.test(file.name) || file.size > PDF_MAX_BYTES) return setPdf('error')
    setPdf('reading')
    try {
      const text = await extractPdfText(file)
      if (!text) return setPdf('empty')
      checker.setCvInput(text)
      setPdf('idle')
    } catch {
      setPdf('error')
    }
  }
  const onDrop = (e: DragEvent) => {
    e.preventDefault()
    setDrag(false)
    void readFile(e.dataTransfer.files[0])
  }

  return (
    <div className="space-y-5">
      <div className="grid gap-5 lg:grid-cols-2">
        <div className="flex min-w-0 flex-col gap-3 rounded-2xl border border-line bg-surface p-5">
          <label htmlFor="cv-input" className="font-semibold">
            {t('checker.cv.label')}
          </label>
          <label
            onDragOver={(e) => (e.preventDefault(), setDrag(true))}
            onDragLeave={() => setDrag(false)}
            onDrop={onDrop}
            className={`flex cursor-pointer items-center justify-center gap-3 rounded-xl border-2 border-dashed px-4 py-6 text-center text-sm transition-colors ${drag ? 'border-accent bg-accent/5' : 'border-line hover:border-accent/60'} ${locked ? 'pointer-events-none opacity-60' : ''}`}
          >
            {pdf === 'reading' ? <LoaderCircle className="size-5 animate-spin" aria-hidden /> : <FileUp className="size-5 text-accent" aria-hidden />}
            <span>{pdf === 'reading' ? t('checker.cv.pdfReading') : drag ? t('checker.cv.dropActive') : t('checker.cv.drop')}</span>
            <input
              type="file"
              disabled={locked}
              accept="application/pdf,.pdf"
              aria-label={t('checker.cv.drop')}
              className="sr-only"
              onChange={(e) => {
                void readFile(e.target.files?.[0])
                e.target.value = ''
              }}
            />
          </label>
          {(pdf === 'empty' || pdf === 'error') && (
            <p role="alert" className="text-sm text-bad">
              {pdf === 'empty' ? t('checker.cv.pdfEmpty') : t('checker.cv.pdfError')}
            </p>
          )}
          <p className="text-center text-xs text-muted">{t('checker.cv.or')}</p>
          <textarea
            id="cv-input"
            dir="auto"
            value={checker.cvInput}
            readOnly={locked}
            onChange={(e) => checker.setCvInput(e.target.value)}
            placeholder={t('checker.cv.placeholder')}
            className={`${field} min-h-72 flex-1 resize-y`}
          />
          <CharCounter n={checker.cvInput.length} max={LIMITS.cv} testId="count-cv" />
        </div>

        <div className="flex min-w-0 flex-col gap-3 rounded-2xl border border-line bg-surface p-5">
          <label htmlFor="job-title" className="font-semibold">
            {t('checker.job.title')}
          </label>
          <input
            id="job-title"
            dir="auto"
            value={checker.jobTitle}
            readOnly={locked}
            onChange={(e) => checker.setJobTitle(e.target.value)}
            placeholder={t('checker.job.titlePlaceholder')}
            className={field}
          />
          <CharCounter n={checker.jobTitle.length} max={LIMITS.title} testId="count-title" />
          <label htmlFor="job-description" className="mt-2 font-semibold">
            {t('checker.job.description')}
          </label>
          <textarea
            id="job-description"
            dir="auto"
            value={checker.jobDescription}
            readOnly={locked}
            onChange={(e) => checker.setJobDescription(e.target.value)}
            placeholder={t('checker.job.descriptionPlaceholder')}
            className={`${field} min-h-72 flex-1 resize-y`}
          />
          <CharCounter n={checker.jobDescription.length} max={LIMITS.job} testId="count-job" />
        </div>
      </div>

      <div className="flex flex-col-reverse gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="ghost" disabled={locked} onClick={checker.loadExample}>
            {t('checker.loadExample')}
          </Button>
          {total > LIMITS.total && (
            <p className="text-sm font-medium text-bad">{t('checker.overTotal', { max: formatNumber(LIMITS.total, lang) })}</p>
          )}
        </div>
        <Button size="lg" variant="secondary" disabled={!checker.canReview} onClick={checker.makePreview}>
          <FileSearch className="size-5" aria-hidden />
          {t('checker.review')}
        </Button>
      </div>
    </div>
  )
}
