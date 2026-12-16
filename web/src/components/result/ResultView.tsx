import { motion } from 'framer-motion'
import { Briefcase, Info, Lightbulb, Radio, Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'
import { useI18n } from '../../i18n/I18nProvider'
import type { MatchAnswer } from '../../lib/types'
import { FitBadge } from './FitBadge'
import { LanguageCard } from './LanguageCard'
import { ScoreRing } from './ScoreRing'
import { SkillChips } from './SkillChips'
import { TextCard } from './TextCard'

export function ResultView({ answer, saved, runLive }: { answer: MatchAnswer; saved: boolean; runLive?: ReactNode }) {
  const { t, lang } = useI18n()
  return (
    <motion.article
      data-testid="result"
      aria-labelledby="result-title"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
      className="scroll-mt-24 rounded-3xl border border-line bg-surface p-5 sm:p-8"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 id="result-title" tabIndex={-1} className="text-2xl font-semibold">
          {t('result.title')}
        </h3>
        <span className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium ${saved ? 'bg-accent/10 text-accent' : 'bg-good-soft text-good'}`}>
          {saved ? <Sparkles className="size-4" aria-hidden /> : <Radio className="size-4" aria-hidden />}
          {t(saved ? 'result.saved.label' : 'result.live.label')}
        </span>
      </div>

      {saved && runLive && (
        <div className="mt-5 rounded-2xl border border-dashed border-accent/40 bg-accent/5 p-4 sm:p-5">
          <p className="text-sm text-muted">{t('result.saved.hint')}</p>
          <div className="mt-4">{runLive}</div>
        </div>
      )}

      <div className="mt-7 grid items-start gap-8 md:grid-cols-[auto_1fr]">
        <div className="flex flex-col items-center gap-4">
          <ScoreRing score={answer.score} fit={answer.fit} />
          <FitBadge fit={answer.fit} />
        </div>
        <div className="min-w-0 space-y-6">
          {answer.warning && (
            <p className="flex gap-2 rounded-xl bg-medium-soft p-3 text-sm">
              <Info className="mt-0.5 size-4 shrink-0 text-medium" aria-hidden />
              <span>
                <span className="font-semibold">{t('result.warning')}: </span>
                <span dir="auto" lang="en">
                  {answer.warning}
                </span>
              </span>
            </p>
          )}
          <SkillChips kind="matching" skills={answer.matching_skills} />
          <SkillChips kind="missing" skills={answer.missing_skills} />
        </div>
      </div>

      <div className="mt-8 grid gap-4 sm:grid-cols-2">
        <LanguageCard which="german" check={answer.german} />
        <LanguageCard which="english" check={answer.english} />
        <TextCard icon={Briefcase} title={t('result.experience')} text={answer.experience} />
        <TextCard icon={Lightbulb} title={t('result.tip')} text={answer.tip} />
      </div>

      <div className="mt-6 space-y-1 text-sm text-muted">
        <p>{t('result.disclaimer')}</p>
        {lang !== 'en' && <p data-testid="english-note">{t('result.englishNote')}</p>}
      </div>
    </motion.article>
  )
}
