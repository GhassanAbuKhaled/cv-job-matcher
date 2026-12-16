import type { Impressum } from '../content/impressum'
import { useI18n } from '../i18n/I18nProvider'
import { Modal } from './ui/Modal'

// German law asks for the Impressum; it is given in German and English (doc 16). The Arabic page
// shows the English one.
const TEXT = {
  de: { title: 'Impressum', basis: 'Angaben gemäß § 5 DDG', contact: 'Kontakt', email: 'E-Mail', close: 'Schließen' },
  en: {
    title: 'Legal notice (Impressum)',
    basis: 'Information according to § 5 DDG (German Digital Services Act)',
    contact: 'Contact',
    email: 'Email',
    close: 'Close',
  },
}

export function ImpressumDialog({ open, onClose, impressum }: { open: boolean; onClose: () => void; impressum: Impressum }) {
  const { lang } = useI18n()
  const l = lang === 'de' ? 'de' : 'en'
  const x = TEXT[l]
  return (
    <Modal open={open} onClose={onClose} title={x.title} closeLabel={x.close}>
      {/* Rendered only while open: the email address is not in the page before the click. */}
      {open && (
        <div lang={l} dir="ltr" className="space-y-5 px-6 py-6">
          <section>
            <h3 className="font-sans text-base font-semibold">{x.basis}</h3>
            <address className="mt-1 not-italic text-muted">
              {impressum.name}
              <br />
              {impressum.street}
              <br />
              {impressum.city}
            </address>
          </section>
          <section>
            <h3 className="font-sans text-base font-semibold">{x.contact}</h3>
            <p className="mt-1 text-muted">
              {x.email}:{' '}
              <a href={`mailto:${impressum.email}`} className="text-accent underline underline-offset-2">
                {impressum.email}
              </a>
            </p>
          </section>
        </div>
      )}
    </Modal>
  )
}
