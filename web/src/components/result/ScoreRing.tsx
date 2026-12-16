import { animate, motion, useReducedMotion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { useI18n } from '../../i18n/I18nProvider'
import type { Fit } from '../../lib/types'

/** The score as a ring that fills from 0, with the number counting up beside it. */
export function ScoreRing({
  score,
  fit,
  size = 176,
  stroke = 12,
  testId = 'score',
}: {
  score: number
  fit: Fit
  size?: number
  stroke?: number
  testId?: string
}) {
  const { t } = useI18n()
  const reduce = useReducedMotion()
  const r = (size - stroke) / 2
  const c = 2 * Math.PI * r
  const [shown, setShown] = useState(reduce ? score : 0)

  useEffect(() => {
    if (reduce) {
      setShown(score)
      return
    }
    const ctl = animate(0, score, { duration: 1.4, ease: [0.22, 1, 0.36, 1], onUpdate: (v) => setShown(Math.round(v)) })
    return () => ctl.stop()
  }, [score, reduce])

  return (
    <div role="img" aria-label={t('result.scoreAria', { n: score })} className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="var(--ring-track)" strokeWidth={stroke} />
        <motion.circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          fill="none"
          stroke={`var(--${fit})`}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={c}
          initial={{ strokeDashoffset: reduce ? c * (1 - score / 100) : c }}
          animate={{ strokeDashoffset: c * (1 - score / 100) }}
          transition={{ duration: 1.4, ease: [0.22, 1, 0.36, 1] }}
        />
      </svg>
      <div className="absolute inset-0 grid place-content-center text-center" aria-hidden>
        <span data-testid={testId} className="font-head font-semibold tabular-nums leading-none" style={{ fontSize: size * 0.3 }}>
          {shown}
        </span>
        <span className="mt-1 text-xs text-muted">{t('result.outOf')}</span>
      </div>
    </div>
  )
}
