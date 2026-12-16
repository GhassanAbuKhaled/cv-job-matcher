import { motion } from 'framer-motion'
import { Check, Cpu, FileText, Globe, Sparkles, Target, X } from 'lucide-react'
import { FACTS } from '../content/facts'
import { EXAMPLE } from '../example/example'
import { formatNumber } from '../i18n/format'
import { useI18n } from '../i18n/I18nProvider'
import { Button } from './ui/Button'
import { FitBadge } from './result/FitBadge'
import { ScoreRing } from './result/ScoreRing'

export function Hero({ onTryExample, onCheckMine }: { onTryExample: () => void; onCheckMine: () => void }) {
  const { t, lang } = useI18n()
  const facts = [
    { icon: Cpu, text: t('hero.fact.model') },
    { icon: Target, text: t('hero.fact.error', { n: formatNumber(FACTS.meanError, lang, 1) }) },
    { icon: Globe, text: t('hero.fact.gpu') },
  ]
  return (
    <section id="top" className="relative overflow-hidden">
      <div className="hero-glow" aria-hidden />
      <div className="relative mx-auto grid max-w-6xl grid-cols-[minmax(0,1fr)] items-center gap-12 px-5 pb-20 pt-14 sm:px-8 sm:pb-28 sm:pt-20 lg:grid-cols-[1.15fr_0.85fr] lg:gap-16">
        <div>
          <h1 className="max-w-[16ch] text-[2.6rem] font-semibold sm:text-6xl lg:text-[4.25rem]">{t('hero.title')}</h1>
          <p className="mt-6 max-w-[58ch] text-lg text-muted">{t('hero.lead')}</p>
          <div className="mt-9 flex flex-wrap gap-3">
            <Button size="lg" onClick={onTryExample}>
              <Sparkles className="size-5" aria-hidden />
              {t('hero.tryExample')}
            </Button>
            <Button size="lg" variant="secondary" onClick={onCheckMine}>
              <FileText className="size-5" aria-hidden />
              {t('hero.checkMine')}
            </Button>
          </div>
          <ul className="mt-10 flex flex-col gap-3 text-sm text-muted sm:flex-row sm:flex-wrap sm:gap-x-6">
            {facts.map(({ icon: Icon, text }) => (
              <li key={text} className="flex items-center gap-2">
                <Icon className="size-4 text-accent" aria-hidden />
                {text}
              </li>
            ))}
          </ul>
        </div>
        <HeroCard />
      </div>
    </section>
  )
}

/** A real answer of the model for the example pair: the product, shown first. */
function HeroCard() {
  const { t } = useI18n()
  const a = EXAMPLE.savedAnswer
  return (
    <motion.figure
      initial={{ opacity: 0, y: 16 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.6, ease: [0.22, 1, 0.36, 1] }}
      className="relative mx-auto w-full max-w-md rounded-[28px] border border-line bg-surface/85 p-6 shadow-[0_40px_90px_-40px_rgb(67_56_202/0.45)] backdrop-blur sm:p-7"
    >
      <figcaption className="text-sm">
        <span className="flex items-center gap-1.5 text-muted">
          <Sparkles className="size-4 text-violet" aria-hidden />
          {t('hero.card.label')}
        </span>
        <span className="mt-1 block font-medium">{t('hero.card.job')}</span>
      </figcaption>
      <div className="mt-6 flex flex-wrap items-center gap-6">
        <ScoreRing score={a.score} fit={a.fit} size={132} stroke={11} testId="hero-score" />
        <div className="min-w-0 flex-1 basis-36">
          <FitBadge fit={a.fit} />
          <ul className="mt-4 flex flex-wrap gap-1.5 text-xs" dir="ltr">
            {a.matching_skills.slice(0, 4).map((s) => (
              <li key={s} className="inline-flex items-center gap-1 rounded-full bg-good-soft px-2 py-1 font-medium text-good">
                <Check className="size-3" aria-hidden />
                {s}
              </li>
            ))}
            {a.missing_skills.slice(0, 2).map((s) => (
              <li key={s} className="inline-flex items-center gap-1 rounded-full bg-bad-soft px-2 py-1 font-medium text-bad">
                <X className="size-3" aria-hidden />
                {s}
              </li>
            ))}
          </ul>
        </div>
      </div>
      <p className="mt-6 border-t border-line pt-4 text-sm leading-relaxed text-muted" dir="ltr" lang="en">
        {a.tip}
      </p>
    </motion.figure>
  )
}
