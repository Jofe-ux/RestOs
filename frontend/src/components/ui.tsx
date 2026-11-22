import type { ReactNode } from 'react'

export function Icon({ name, className = '' }: { name: string; className?: string }) {
  return (
    <span className={`material-symbols-outlined text-[18px] ${className}`} aria-hidden="true">
      {name}
    </span>
  )
}

type Tone = 'ok' | 'warn' | 'bad' | 'info' | 'mute'
const tones: Record<Tone, string> = {
  ok: 'bg-primary-fixed/50 text-on-primary-fixed-variant',
  warn: 'bg-secondary-fixed text-on-secondary-fixed-variant',
  bad: 'bg-error-container text-on-error-container',
  info: 'bg-[#E0F2FE] text-[#0369A1]',
  mute: 'bg-surface-container text-on-surface-variant',
}

export function StatusChip({ tone = 'mute', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex items-center rounded-full px-space-sm py-0.5 text-label-sm uppercase ${tones[tone]}`}>{children}</span>
  )
}

export function PageHeader({ eyebrow, title, description }: { eyebrow?: string; title: string; description?: string }) {
  return (
    <header className="flex flex-col gap-space-xs">
      {eyebrow && <div className="text-label-sm uppercase tracking-wider text-primary">{eyebrow}</div>}
      <h1 className="text-headline-xl tracking-tight text-on-surface">{title}</h1>
      {description && <p className="max-w-2xl text-body-md text-on-surface-variant">{description}</p>}
    </header>
  )
}

export function StatCard({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="flex flex-col gap-space-sm rounded-xl bg-surface-container-lowest p-space-lg shadow-sm">
      <span className="text-label-md uppercase text-on-surface-variant">{label}</span>
      <span className="text-headline-lg tabular-nums">{value}</span>
      {hint && <span className="text-body-sm text-on-surface-variant">{hint}</span>}
    </div>
  )
}
