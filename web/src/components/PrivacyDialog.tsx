import { X } from 'lucide-react'
import { useEffect, useRef } from 'react'
import type { Dict } from '../i18n/en'
import { useI18n } from '../i18n/I18nProvider'

const GITHUB_PRIVACY = 'https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement'

type Part = { title: keyof Dict; body: keyof Dict; link?: boolean }
const COMMON_START: Part[] = [
  { title: 'privacy.who.title', body: 'privacy.who.body' },
  { title: 'privacy.hosting.title', body: 'privacy.hosting.body', link: true },
  { title: 'privacy.tracking.title', body: 'privacy.tracking.body' },
]
const SHORT: Part[] = [
  { title: 'privacy.short.example.title', body: 'privacy.short.example.body' },
  { title: 'privacy.short.text.title', body: 'privacy.short.text.body' },
]
// The full notice for own CVs: shown only with VITE_OWN_CV=on (draft, see doc 15).
const FULL: Part[] = [
  { title: 'privacy.full.open.title', body: 'privacy.full.open.body' },
  SHORT[0],
  { title: 'privacy.full.what.title', body: 'privacy.full.what.body' },
  { title: 'privacy.full.cleaning.title', body: 'privacy.full.cleaning.body' },
  { title: 'privacy.full.where.title', body: 'privacy.full.where.body' },
  { title: 'privacy.full.basis.title', body: 'privacy.full.basis.body' },
]
const RIGHTS: Part = { title: 'privacy.rights.title', body: 'privacy.rights.body' }

export function PrivacyDialog({ open, onClose, full }: { open: boolean; onClose: () => void; full: boolean }) {
  const { t } = useI18n()
  const ref = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const d = ref.current
    if (!d) return
    if (open && !d.open) {
      try {
        d.showModal()
      } catch {
        d.setAttribute('open', '')
      }
    } else if (!open && d.open) {
      d.close()
    }
  }, [open])

  const parts = [...COMMON_START, ...(full ? FULL : SHORT), RIGHTS]
  return (
    <dialog
      ref={ref}
      aria-labelledby="privacy-title"
      onClose={onClose}
      onClick={(e) => e.target === e.currentTarget && onClose()}
      className="m-auto max-h-[85dvh] w-[min(42rem,calc(100%-2rem))] overflow-y-auto rounded-3xl border border-line bg-surface p-0 text-ink shadow-2xl backdrop:bg-black/50 backdrop:backdrop-blur-sm"
    >
      <div className="sticky top-0 flex items-center justify-between border-b border-line bg-surface px-6 py-4">
        <h2 id="privacy-title" className="text-xl font-semibold">
          {t('privacy.title')}
        </h2>
        <button type="button" onClick={onClose} aria-label={t('privacy.close')} className="grid size-9 place-items-center rounded-full hover:bg-surface-2">
          <X className="size-5" aria-hidden />
        </button>
      </div>
      <div className="space-y-5 px-6 py-6">
        {parts.map((p) => (
          <section key={p.title}>
            <h3 className="font-sans text-base font-semibold">{t(p.title)}</h3>
            <p className="mt-1 text-[0.95rem] text-muted">
              {t(p.body)}
              {p.link && (
                <>
                  {' '}
                  <a href={GITHUB_PRIVACY} target="_blank" rel="noopener noreferrer" className="text-accent underline underline-offset-2">
                    {t('privacy.githubLink')}
                  </a>
                </>
              )}
            </p>
          </section>
        ))}
      </div>
    </dialog>
  )
}
