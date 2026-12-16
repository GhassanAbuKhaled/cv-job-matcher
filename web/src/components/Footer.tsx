import { useState } from 'react'
import { config } from '../config'
import { IMPRESSUM, impressumMissing, type Impressum } from '../content/impressum'
import { useI18n } from '../i18n/I18nProvider'
import { EmailLink } from './EmailLink'
import { ImpressumDialog } from './ImpressumDialog'
import { PrivacyDialog } from './PrivacyDialog'
import { BrandMark, GitHubIcon, LinkedInIcon } from './ui/BrandIcons'

const linkClass = 'inline-flex items-center gap-2 text-sm text-muted transition-colors hover:text-ink'

export function Footer({ ownCv, impressum = IMPRESSUM }: { ownCv: boolean; impressum?: Impressum }) {
  const { t } = useI18n()
  const [privacy, setPrivacy] = useState(false)
  const [legal, setLegal] = useState(false)
  // No Impressum link until web/src/content/impressum.ts is filled in (doc 16).
  const hasImpressum = impressumMissing(impressum).length === 0
  return (
    <footer id="contact" className="border-t border-line">
      <div className="mx-auto flex max-w-6xl flex-col gap-8 px-5 py-10 sm:flex-row sm:items-center sm:justify-between sm:px-8">
        <div className="flex items-center gap-3">
          <BrandMark className="size-6" />
          <p className="text-sm text-muted">
            {t('footer.copyright')}. {t('footer.license')}.
          </p>
        </div>
        <nav className="flex flex-wrap items-center gap-x-6 gap-y-3">
          <a href={config.links.github} target="_blank" rel="noopener noreferrer" className={linkClass}>
            <GitHubIcon />
            GitHub
          </a>
          <a href={config.links.linkedin} target="_blank" rel="noopener noreferrer" className={linkClass}>
            <LinkedInIcon />
            LinkedIn
          </a>
          <EmailLink className={linkClass}>{t('about.links.email')}</EmailLink>
          <button type="button" onClick={() => setPrivacy(true)} className={`${linkClass} underline-offset-4 hover:underline`}>
            {t('footer.privacy')}
          </button>
          {hasImpressum && (
            <button type="button" onClick={() => setLegal(true)} className={`${linkClass} underline-offset-4 hover:underline`}>
              {t('footer.impressum')}
            </button>
          )}
        </nav>
      </div>
      <PrivacyDialog open={privacy} onClose={() => setPrivacy(false)} full={ownCv} impressum={impressum} />
      {hasImpressum && <ImpressumDialog open={legal} onClose={() => setLegal(false)} impressum={impressum} />}
    </footer>
  )
}
