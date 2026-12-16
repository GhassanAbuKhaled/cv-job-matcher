import { animate, useInView, useReducedMotion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import { formatNumber } from '../../i18n/format'
import { useI18n } from '../../i18n/I18nProvider'

/** A number that counts up once when it scrolls into view. Screen readers get the final value. */
export function CountUp({ value, digits = 0, prefix = '', suffix = '' }: { value: number; digits?: number; prefix?: string; suffix?: string }) {
  const { lang } = useI18n()
  const reduce = useReducedMotion()
  const ref = useRef<HTMLSpanElement>(null)
  const inView = useInView(ref, { once: true, margin: '0px 0px -15% 0px' })
  const [shown, setShown] = useState(reduce ? value : 0)

  useEffect(() => {
    if (reduce) {
      setShown(value)
      return
    }
    if (!inView) return
    const ctl = animate(0, value, { duration: 1.2, ease: [0.22, 1, 0.36, 1], onUpdate: setShown })
    return () => ctl.stop()
  }, [inView, value, reduce])

  const fmt = (n: number) => `${prefix}${formatNumber(n, lang, digits)}${suffix}`
  return (
    <span ref={ref}>
      <span className="sr-only">{fmt(value)}</span>
      <span aria-hidden dir="ltr" className="tabular-nums">
        {fmt(shown)}
      </span>
    </span>
  )
}
