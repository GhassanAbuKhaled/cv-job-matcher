import { Mail } from 'lucide-react'
import type { MouseEvent, ReactNode } from 'react'
import { buildEmail } from '../lib/email'

/** The address is put into the link only when it is clicked (never in the static HTML). */
export function EmailLink({ children, className = '', iconClassName = 'size-5' }: { children: ReactNode; className?: string; iconClassName?: string }) {
  const onClick = (e: MouseEvent<HTMLAnchorElement>) => {
    e.currentTarget.href = `mailto:${buildEmail()}`
  }
  return (
    <a href="#contact" onClick={onClick} className={className}>
      <Mail className={iconClassName} aria-hidden />
      {children}
    </a>
  )
}
