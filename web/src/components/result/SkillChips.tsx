import { motion } from 'framer-motion'
import { Check, X } from 'lucide-react'
import { useI18n } from '../../i18n/I18nProvider'

export function SkillChips({ kind, skills }: { kind: 'matching' | 'missing'; skills: readonly string[] }) {
  const { t } = useI18n()
  const good = kind === 'matching'
  const Icon = good ? Check : X
  return (
    <div data-testid={`chips-${kind}`}>
      <h4 className="font-sans text-sm font-semibold">{t(good ? 'result.matching' : 'result.missing')}</h4>
      {skills.length === 0 ? (
        <p className="mt-2 text-sm text-muted">{t(good ? 'result.noneMatching' : 'result.noneMissing')}</p>
      ) : (
        <ul className="mt-3 flex flex-wrap gap-2">
          {skills.map((s, i) => (
            <motion.li
              key={`${s}-${i}`}
              data-testid="chip"
              dir="auto"
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: 0.3 + Math.min(i, 12) * 0.04, duration: 0.25 }}
              className={`inline-flex max-w-full items-center gap-1.5 rounded-full px-3 py-1 text-sm font-medium ${good ? 'bg-good-soft text-good' : 'bg-bad-soft text-bad'}`}
            >
              <Icon className="size-3.5 shrink-0" aria-hidden />
              <span className="break-words">{s}</span>
            </motion.li>
          ))}
        </ul>
      )}
    </div>
  )
}
