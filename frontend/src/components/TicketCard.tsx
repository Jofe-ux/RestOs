import type { ReactNode } from 'react'

export type TicketState = 'new' | 'preparing' | 'ready' | 'late'

const border: Record<TicketState, string> = {
  new: 'border-[#0284C7]',
  preparing: 'border-secondary-container',
  ready: 'border-primary-container',
  late: 'border-[#EF4444]',
}

interface TicketCardProps {
  state: TicketState
  title: string
  elapsed: string
  reference: string
  children: ReactNode
  actions?: ReactNode
}

/** Tarjeta de comanda del KDS (DESIGN.md "POS & KDS Order Cards"). El estado real vendrá de `kitchen_ticket_items`. */
export function TicketCard({ state, title, elapsed, reference, children, actions }: TicketCardProps) {
  return (
    <article data-state={state} className={`flex flex-col gap-space-sm rounded-xl border-2 bg-surface-container-lowest p-space-md ${border[state]}`}>
      <header className="flex items-baseline justify-between gap-space-sm">
        <h3 className="text-headline-sm uppercase">{title}</h3>
        <span className="text-label-lg tabular-nums">{elapsed}</span>
      </header>
      <span className="text-label-sm uppercase tracking-wider text-on-surface-variant">{reference}</span>
      <div className="flex flex-col gap-1 text-body-md">{children}</div>
      {actions && <footer className="mt-space-sm">{actions}</footer>}
    </article>
  )
}
