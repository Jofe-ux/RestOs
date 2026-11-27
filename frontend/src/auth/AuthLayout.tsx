import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { brand } from '../brand'
import { Icon } from '../components/ui'

const FEATURES = [
  ['sync', 'auth.brand.live'],
  ['shield_lock', 'auth.brand.isolated'],
  ['tablet_mac', 'auth.brand.pwa'],
] as const

/** Estructura de las pantallas de acceso (diseño «acceso_login_pin_restoos» de Stitch). */
export function AuthLayout({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  const { t } = useTranslation()
  return (
    <div className="grid min-h-dvh grid-cols-1 bg-background text-on-surface lg:grid-cols-12">
      <aside className="relative hidden flex-col justify-between overflow-hidden bg-inverse-surface p-12 text-inverse-on-surface lg:col-span-5 lg:flex">
        <div className="absolute -right-24 -top-24 h-96 w-96 rounded-full bg-primary-container/15" />
        <div className="absolute -left-16 bottom-10 h-72 w-72 rounded-full bg-primary-container/10" />
        <div className="relative flex items-center gap-3">
          <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-primary-container">
            <Icon name="restaurant" className="text-[22px] text-on-primary-container" />
          </div>
          <div className="flex flex-col">
            <span className="text-headline-md leading-none">{brand.name}</span>
            <span className="text-label-sm uppercase tracking-widest text-outline-variant">{t('auth.brand.tagline')}</span>
          </div>
        </div>
        <div className="relative flex max-w-md flex-col gap-space-lg">
          <p className="text-headline-xl">{t('auth.brand.headline')}</p>
          <p className="text-body-lg text-outline-variant">{t('auth.brand.summary')}</p>
          <ul className="flex flex-col gap-space-sm">
            {FEATURES.map(([icon, key]) => (
              <li key={key} className="flex items-center gap-3 text-body-md">
                <Icon name={icon} className="text-[22px] text-primary-fixed-dim" />
                {t(key)}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-body-sm text-outline-variant">{t('auth.brand.provisional', { name: brand.name })}</p>
      </aside>
      <main className="flex items-center justify-center p-space-lg sm:p-space-xl lg:col-span-7">
        <div className="flex w-full max-w-md flex-col gap-space-lg">
          <div className="flex items-center gap-3 lg:hidden">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary">
              <Icon name="restaurant" className="text-[22px] text-on-primary" />
            </div>
            <span className="text-headline-md">{brand.name}</span>
          </div>
          <section className="flex flex-col gap-space-lg rounded-2xl bg-surface-container-lowest p-space-xl shadow-sm">
            <div className="flex flex-col gap-1">
              <h1 className="text-headline-lg">{title}</h1>
              {description && <p className="text-body-md text-on-surface-variant">{description}</p>}
            </div>
            {children}
          </section>
        </div>
      </main>
    </div>
  )
}
