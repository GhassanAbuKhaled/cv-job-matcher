import type { ReactNode } from 'react'

export function Section(props: { id: string; title: string; lead?: string; children: ReactNode; className?: string }) {
  return (
    <section id={props.id} aria-labelledby={`${props.id}-title`} className={`py-20 sm:py-28 ${props.className ?? ''}`}>
      <div className="mx-auto max-w-6xl px-5 sm:px-8">
        <h2 id={`${props.id}-title`} className="text-3xl font-semibold sm:text-4xl">
          {props.title}
        </h2>
        {props.lead && <p className="mt-4 max-w-2xl text-lg text-muted">{props.lead}</p>}
        <div className="mt-10 sm:mt-12">{props.children}</div>
      </div>
    </section>
  )
}
