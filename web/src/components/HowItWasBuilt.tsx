import { ClipboardCheck, Cpu, Database, GraduationCap, Server, type LucideIcon } from 'lucide-react'
import { Fragment, type ReactNode } from 'react'
import { FACTS as F } from '../content/facts'
import type { Dict } from '../i18n/en'
import { formatNumber as n, formatUsd } from '../i18n/format'
import { useI18n, type Lang } from '../i18n/I18nProvider'
import { Reveal } from './ui/Reveal'
import { Section } from './ui/Section'

type Step = { id: string; icon: LucideIcon; title: keyof Dict; body: keyof Dict; vars: (l: Lang) => Record<string, string> }

const STEPS: Step[] = [
  {
    id: 'data',
    icon: Database,
    title: 'how.data.title',
    body: 'how.data.body',
    vars: (l) => ({ rawAds: n(F.rawAds, l), extractModel: F.extractModel, itAds: n(F.itAds, l), cvs: n(F.cvs, l), messy: n(F.messyCvs, l), pairs: n(F.pairs, l) }),
  },
  {
    id: 'teacher',
    icon: GraduationCap,
    title: 'how.teacher.title',
    body: 'how.teacher.body',
    vars: (l) => ({ teacherModel: F.teacherModel, pairs: n(F.pairs, l), cost: formatUsd(F.teacherCostUsd, l) }),
  },
  {
    id: 'training',
    icon: Cpu,
    title: 'how.training.title',
    body: 'how.training.body',
    vars: (l) => ({
      baseModel: F.baseModel,
      rank: n(F.loraRank, l),
      trainPairs: n(F.trainPairs, l),
      epochs: n(F.epochs, l),
      minutes: n(F.trainMinutes, l),
      gpu: F.trainGpu,
      cost: formatUsd(F.trainCostUsd, l, 2),
    }),
  },
  {
    id: 'exam',
    icon: ClipboardCheck,
    title: 'how.exam.title',
    body: 'how.exam.body',
    vars: (l) => ({
      testPairs: n(F.testPairs, l),
      err: n(F.meanError, l, 1),
      errBase: n(F.meanErrorBase, l, 1),
      fit: n(F.fitSame, l, 1),
      fitBase: n(F.fitSameBase, l, 1),
      f1: n(F.skillsF1, l, 2),
      nsErr: n(F.newStyleMeanError, l, 1),
      nsFit: n(F.newStyleFitSame, l),
    }),
  },
  {
    id: 'api',
    icon: Server,
    title: 'how.api.title',
    body: 'how.api.body',
    vars: (l) => ({ gpu: F.apiGpu, warm: n(F.secondsWarm, l), cold: n(F.secondsCold, l), perVisitor: n(F.limitPerVisitor, l), perDay: n(F.limitPerDay, l) }),
  },
]

/** The translated sentence with its numbers set in bold, so the facts can be scanned. */
function rich(template: string, vars: Record<string, string>): ReactNode {
  return template.split(/\{(\w+)\}/).map((part, i) =>
    i % 2 === 1 && part in vars ? (
      <strong key={i} className="font-semibold text-ink">
        <bdi>{vars[part]}</bdi>
      </strong>
    ) : (
      <Fragment key={i}>{part}</Fragment>
    ),
  )
}

export function HowItWasBuilt() {
  const { t, lang } = useI18n()
  return (
    <Section id="how" title={t('how.title')} lead={t('how.lead')}>
      <ol className="relative">
        <span aria-hidden className="absolute inset-y-6 start-5 w-px bg-gradient-to-b from-violet via-accent to-teal lg:start-1/2" />
        {STEPS.map((s, i) => {
          const Icon = s.icon
          const left = i % 2 === 0
          return (
            <li key={s.id} className="relative grid grid-cols-[2.5rem_1fr] gap-x-5 pb-8 last:pb-0 lg:grid-cols-[1fr_3rem_1fr] lg:gap-x-10 lg:pb-0">
              <span className="relative z-10 col-start-1 row-start-1 grid size-10 place-items-center rounded-full border border-line bg-surface text-accent shadow-sm lg:col-start-2 lg:mx-auto lg:mt-6">
                <Icon className="size-5" aria-hidden />
              </span>
              <Reveal delay={0.05} className={`col-start-2 row-start-1 min-w-0 ${left ? 'lg:col-start-1' : 'lg:col-start-3'} lg:py-2`}>
                <div className="rounded-2xl border border-line bg-surface p-5 sm:p-6">
                  <h3 className="flex items-baseline gap-2 text-xl font-semibold">
                    <span className="text-sm font-medium tabular-nums text-muted">{n(i + 1, lang)}</span>
                    {t(s.title)}
                  </h3>
                  <p className="mt-2 text-[0.95rem] leading-relaxed text-muted">{rich(t(s.body), s.vars(lang))}</p>
                </div>
              </Reveal>
            </li>
          )
        })}
      </ol>
    </Section>
  )
}
