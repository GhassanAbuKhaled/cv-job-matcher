import type { Dict } from '../i18n/en'
import { useI18n } from '../i18n/I18nProvider'
import { EmailLink } from './EmailLink'
import { Modal } from './ui/Modal'

const GITHUB_PRIVACY = 'https://docs.github.com/site-policy/privacy-policies/github-general-privacy-statement'

// link: GitHub's privacy statement; email: an email link (the open dialog covers the footer's link).
// A body with line breaks is shown as a list.
type Part = { title: keyof Dict; body: keyof Dict; link?: boolean; email?: boolean }
const HOSTING: Part[] = [
  { title: 'privacy.hosting.title', body: 'privacy.hosting.body', link: true },
  { title: 'privacy.tracking.title', body: 'privacy.tracking.body' },
]
// Launch mode: only the example can be sent.
const SHORT: Part[] = [
  { title: 'privacy.who.title', body: 'privacy.who.body', email: true },
  ...HOSTING,
  { title: 'privacy.short.example.title', body: 'privacy.short.example.body' },
  { title: 'privacy.short.text.title', body: 'privacy.short.text.body' },
]
// Own CVs (VITE_OWN_CV=on): the full notice (doc 16).
const FULL: Part[] = [
  { title: 'privacy.who.title', body: 'privacy.who.body', email: true },
  ...HOSTING,
  { title: 'privacy.full.open.title', body: 'privacy.full.open.body' },
  { title: 'privacy.full.what.title', body: 'privacy.full.what.body' },
  { title: 'privacy.full.cleaning.title', body: 'privacy.full.cleaning.body' },
  { title: 'privacy.full.where.title', body: 'privacy.full.where.body' },
  { title: 'privacy.full.storage.title', body: 'privacy.full.storage.body' },
  { title: 'privacy.full.processors.title', body: 'privacy.full.processors.body' },
  { title: 'privacy.full.basis.title', body: 'privacy.full.basis.body' },
  { title: 'privacy.full.decision.title', body: 'privacy.full.decision.body' },
]
const RIGHTS: Part = { title: 'privacy.rights.title', body: 'privacy.rights.body', email: true }

// Both notices name the controller with the page's email link as the contact; no postal
// address (own CVs went on without an Impressum, decision 2026-12-17, doc 16).
export function PrivacyDialog({ open, onClose, full }: { open: boolean; onClose: () => void; full: boolean }) {
  const { t } = useI18n()

  const parts = [...(full ? FULL : SHORT), RIGHTS]
  return (
    <Modal open={open} onClose={onClose} title={t('privacy.title')} closeLabel={t('privacy.close')}>
      <div className="space-y-5 px-6 py-6">
        {parts.map((p) => {
          const body = t(p.body)
          const extras = (
            <>
              {p.link && (
                <>
                  {' '}
                  <a href={GITHUB_PRIVACY} target="_blank" rel="noopener noreferrer" className="text-accent underline underline-offset-2">
                    {t('privacy.githubLink')}
                  </a>
                </>
              )}
              {p.email && (
                <>
                  {' '}
                  <EmailLink className="inline-flex items-center gap-1 text-accent underline underline-offset-2" iconClassName="size-4">
                    {t('privacy.emailLink')}
                  </EmailLink>
                </>
              )}
            </>
          )
          return (
            <section key={p.body}>
              <h3 className="font-sans text-base font-semibold">{t(p.title)}</h3>
              {body.includes('\n') ? (
                <ul className="mt-1 list-disc space-y-1 ps-5 text-[0.95rem] text-muted">
                  {body.split('\n').map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-[0.95rem] text-muted">
                  {body}
                  {extras}
                </p>
              )}
            </section>
          )
        })}
      </div>
    </Modal>
  )
}
