import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { StatusChip } from '../components/ui'

export const input =
  'h-11 w-full rounded-lg bg-surface-container-low px-space-md text-body-lg lg:text-body-md focus:outline-none focus:ring-2 focus:ring-primary-container'
export const primary = 'h-11 rounded-lg bg-primary px-space-lg text-label-lg text-on-primary disabled:opacity-60'
export const plain = 'min-h-[44px] rounded-lg px-space-md text-label-lg text-primary hover:bg-surface-container-low disabled:opacity-60'
export const danger = 'min-h-[44px] rounded-lg px-space-md text-label-lg text-error hover:bg-error-container disabled:opacity-60'
export const row = 'flex flex-wrap items-center gap-space-sm py-space-sm'

export function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-space-md rounded-xl bg-surface-container-lowest p-space-lg shadow-sm">
      <h2 className="text-headline-md">{title}</h2>
      {children}
    </section>
  )
}

export function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-space-xs text-label-md text-on-surface-variant">
      {label}
      {children}
    </label>
  )
}

const TONES = { active: 'ok', trialing: 'info', grace: 'warn', restricted: 'bad', expired_trial: 'bad', suspended: 'bad', cancelled: 'mute' } as const

export function SubscriptionChip({ status }: { status: string | undefined }) {
  const { t } = useTranslation()
  if (!status) return <StatusChip tone="mute">{t('admin.status.none')}</StatusChip>
  return <StatusChip tone={TONES[status as keyof typeof TONES] ?? 'mute'}>{t(`admin.status.${status}`)}</StatusChip>
}

/** Estado de carga y error comunes a las pantallas. */
export function Loaded<T>({ query, children }: { query: { data: T | undefined; isError: boolean }; children: (data: T) => ReactNode }) {
  const { t } = useTranslation()
  if (query.isError) return <p role="alert" className="text-error">{t('users.loadError')}</p>
  if (query.data === undefined) return <p role="status">{t('admin.loading')}</p>
  return <>{children(query.data)}</>
}

export function Pager({ offset, count, size, onChange }: { offset: number; count: number; size: number; onChange: (offset: number) => void }) {
  const { t } = useTranslation()
  if (offset === 0 && count < size) return null
  return (
    <div className="flex justify-between">
      <button type="button" className={plain} disabled={offset === 0} onClick={() => onChange(Math.max(0, offset - size))}>
        {t('admin.previous')}
      </button>
      <button type="button" className={plain} disabled={count < size} onClick={() => onChange(offset + size)}>
        {t('admin.next')}
      </button>
    </div>
  )
}
