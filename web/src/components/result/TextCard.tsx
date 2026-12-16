import type { LucideIcon } from 'lucide-react'

export function TextCard({ icon: Icon, title, text }: { icon: LucideIcon; title: string; text: string }) {
  return (
    <div className="rounded-2xl border border-line bg-surface p-5">
      <h4 className="flex items-center gap-2 font-sans font-semibold">
        <Icon className="size-4 text-accent" aria-hidden />
        {title}
      </h4>
      <p dir="auto" lang="en" className="mt-2 text-[0.95rem] leading-relaxed text-muted">
        {text}
      </p>
    </div>
  )
}
