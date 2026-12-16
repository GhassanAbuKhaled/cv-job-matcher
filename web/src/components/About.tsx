import { Eye, Gauge, ShieldCheck, Trash2, type LucideIcon } from 'lucide-react'
import { config } from '../config'
import { FACTS as F } from '../content/facts'
import { formatNumber } from '../i18n/format'
import { useI18n } from '../i18n/I18nProvider'
import { EmailLink } from './EmailLink'
import { GitHubIcon, LinkedInIcon } from './ui/BrandIcons'
import { CountUp } from './ui/CountUp'
import { Section } from './ui/Section'

const RESPONSIBLE: { icon: LucideIcon; key: 'about.responsible.1' | 'about.responsible.2' | 'about.responsible.3' | 'about.responsible.4' }[] = [
  { icon: ShieldCheck, key: 'about.responsible.1' },
  { icon: Eye, key: 'about.responsible.2' },
  { icon: Trash2, key: 'about.responsible.3' },
  { icon: Gauge, key: 'about.responsible.4' },
]

/** Trained vs untrained, as two bars on the same scale. */
function Compare({ trained, untrained, max, digits, suffix = '' }: { trained: number; untrained: number; max: number; digits: number; suffix?: string }) {
  const { t, lang } = useI18n()
  const rows = [
    { label: t('about.trained'), v: trained, cls: 'bg-accent' },
    { label: t('about.untrained'), v: untrained, cls: 'bg-muted/40' },
  ]
  return (
    <dl className="mt-5 space-y-2">
      {rows.map((r) => (
        <div key={r.label} className="grid grid-cols-[5.5rem_1fr_3.5rem] items-center gap-3 text-sm">
          <dt className="text-muted">{r.label}</dt>
          <div aria-hidden className="h-2 overflow-hidden rounded-full bg-surface-2">
            <div className={`h-full rounded-full ${r.cls}`} style={{ width: `${(r.v / max) * 100}%` }} />
          </div>
          <dd dir="ltr" className="text-end tabular-nums">
            {formatNumber(r.v, lang, digits)}
            {suffix}
          </dd>
        </div>
      ))}
    </dl>
  )
}

export function About() {
  const { t, lang } = useI18n()
  const stats = [
    {
      label: t('about.stat.error'),
      big: <CountUp value={F.meanError} digits={1} />,
      note: t('about.stat.error.note'),
      extra: <Compare trained={F.meanError} untrained={F.meanErrorBase} max={F.meanErrorBase} digits={1} />,
    },
    {
      label: t('about.stat.fit'),
      big: <CountUp value={Math.round(F.fitSame)} suffix="%" />,
      note: t('about.stat.fit.note'),
      extra: <Compare trained={F.fitSame} untrained={F.fitSameBase} max={100} digits={1} suffix="%" />,
    },
    {
      label: t('about.stat.fair'),
      big: <CountUp value={F.fairnessGap} digits={1} prefix="+" />,
      note: t('about.stat.fair.note', { teacher: formatNumber(F.fairnessGapTeacher, lang, 1) }),
      extra: null,
    },
  ]
  const link = 'inline-flex items-center gap-2 rounded-full border border-line bg-surface px-4 py-2 text-sm font-medium transition-colors hover:border-accent hover:text-accent'

  return (
    <Section id="about" title={t('about.title')} lead={t('about.lead')} className="border-t border-line bg-surface-2/40">
      <h3 className="text-xl font-semibold">{t('about.exam.title')}</h3>
      <p className="mt-1 text-muted">{t('about.exam.lead', { n: formatNumber(F.testPairs, lang) })}</p>
      <div className="mt-6 grid gap-4 md:grid-cols-3">
        {stats.map((s) => (
          <div key={s.label} className="flex flex-col rounded-2xl border border-line bg-surface p-6">
            <p className="text-sm font-medium">{s.label}</p>
            <p className="mt-2 font-head text-5xl font-semibold tracking-tight text-accent">{s.big}</p>
            <p className="mt-2 text-sm text-muted">{s.note}</p>
            {s.extra && <div className="mt-auto">{s.extra}</div>}
          </div>
        ))}
      </div>

      <div className="mt-12 grid gap-10 lg:grid-cols-2">
        <div>
          <h3 className="text-xl font-semibold">{t('about.fairness.title')}</h3>
          <p className="mt-3 leading-relaxed text-muted">
            {t('about.fairness.body', { gap: formatNumber(F.fairnessGap, lang, 1), teacher: formatNumber(F.fairnessGapTeacher, lang, 1), cvs: formatNumber(F.fairnessTestCvs, lang) })}
          </p>
        </div>
        <div>
          <h3 className="text-xl font-semibold">{t('about.responsible.title')}</h3>
          <ul className="mt-4 space-y-3">
            {RESPONSIBLE.map(({ icon: Icon, key }) => (
              <li key={key} className="flex gap-3">
                <Icon className="mt-0.5 size-5 shrink-0 text-good" aria-hidden />
                <span className="text-muted">{t(key, { perVisitor: formatNumber(F.limitPerVisitor, lang), perDay: formatNumber(F.limitPerDay, lang) })}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      <div className="mt-12 flex flex-col gap-4 rounded-2xl border border-line bg-surface p-6 sm:flex-row sm:items-center sm:justify-between">
        <h3 className="text-lg font-semibold">{t('about.links.title')}</h3>
        <div className="flex flex-wrap gap-3">
          <a href={config.links.github} target="_blank" rel="noopener noreferrer" className={link}>
            <GitHubIcon />
            {t('about.links.github')}
          </a>
          <a href={config.links.linkedin} target="_blank" rel="noopener noreferrer" className={link}>
            <LinkedInIcon />
            {t('about.links.linkedin')}
          </a>
          <EmailLink className={link}>{t('about.links.email')}</EmailLink>
        </div>
      </div>
    </Section>
  )
}
