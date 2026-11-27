import { useState } from 'react'
import { Navigate, NavLink, Outlet } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { useMe, visibleNav } from '../auth/me'
import { BranchSelector } from '../auth/BranchSelector'
import { SessionMenu } from '../auth/SessionMenu'
import { SubscriptionBanner } from '../auth/SubscriptionBanner'
import { StaffMenu } from '../admin/session'
import { useStaff } from '../admin/staff'
import { brand } from '../brand'
import { BackendStatus } from '../components/BackendStatus'
import { ConnectivityBanner } from '../components/ConnectivityBanner'
import { Icon } from '../components/ui'
import { staffNav, type NavGroup } from './nav'

interface ShellProps {
  groups: NavGroup[]
  variant: 'restaurant' | 'superadmin'
}

/**
 * Shell único por tipo de panel (A-11): sidebar agrupado + cabecera. El del restaurante es claro y el de
 * superadmin oscuro, como en los diseños de Stitch. En pantallas menores a `lg` el menú es un cajón
 * que se abre con el botón de la cabecera.
 */
export function Shell({ groups, variant }: ShellProps) {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const dark = variant === 'superadmin'
  const me = useMe(!(variant === 'superadmin')).data
  const staff = useStaff(variant === 'superadmin').data
  // Cada panel muestra solo lo permitido; el servidor lo verifica de todos modos.
  // Cuenta suspendida o cancelada: solo propietario y administrador siguen dentro (RN-SUB-11).
  const blocked =
    !dark &&
    (me?.subscription_status === 'suspended' || me?.subscription_status === 'cancelled') &&
    !me.roles.some((role) => role === 'PRO' || role === 'ADM')
  const menu = dark ? staffNav(staff?.permissions ?? []) : blocked ? [] : visibleNav(groups, me)
  // Propietario y administrador activan el segundo factor antes de usar el panel (el servidor lo exige).
  if (!dark && me?.mfa_enrollment_required) return <Navigate to="/seguridad" replace />
  const subtitle = dark ? t('shell.superadminSubtitle') : t('shell.restaurantSubtitle')
  return (
    <div className="min-h-screen bg-background text-on-surface" data-shell={variant}>
      {open && <div className="fixed inset-0 z-40 bg-[#0F172A]/40 lg:hidden" data-testid="scrim" onClick={() => setOpen(false)} />}
      <aside
        id="main-menu"
        data-open={open}
        className={`fixed left-0 top-0 z-50 flex h-screen w-72 flex-col justify-between overflow-y-auto shadow-[0_1px_8px_rgba(0,0,0,0.04)] transition-transform duration-200 lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        } ${dark ? 'bg-inverse-surface text-inverse-on-surface' : 'bg-surface-container-lowest'}`}
      >
        <div className="flex flex-col">
          <div className="flex h-16 shrink-0 items-center gap-3 px-6">
            <div className={`flex h-9 w-9 items-center justify-center rounded-lg ${dark ? 'bg-primary-container' : 'bg-primary'}`}>
              <Icon name={dark ? 'admin_panel_settings' : 'restaurant'} className={`text-[22px] ${dark ? 'text-on-primary-container' : 'text-on-primary'}`} />
            </div>
            <div className="flex flex-col">
              <span className="text-headline-sm leading-none tracking-tight">{brand.name}</span>
              <span className={`text-label-sm uppercase tracking-wider ${dark ? 'text-outline-variant' : 'text-on-surface-variant'}`}>{subtitle}</span>
            </div>
          </div>
          <nav className="flex flex-col gap-6 px-3 py-4" aria-label={subtitle}>
            {menu.map((group) => (
              <div key={group.key} className="flex flex-col gap-1">
                <span className={`px-3 text-label-sm uppercase tracking-wider ${dark ? 'text-outline-variant' : 'text-outline'}`}>
                  {t(`nav.groups.${group.key}`)}
                </span>
                {group.items.map((item) => (
                  <NavLink
                    key={item.key}
                    to={item.path}
                    data-permission={[item.permission].flat().join(' ')}
                    data-module={item.module}
                    onClick={() => setOpen(false)}
                    className={({ isActive }) =>
                      `flex min-h-[44px] items-center gap-3 rounded-lg px-3 py-2 transition-colors ${
                        isActive
                          ? 'bg-primary-container font-bold text-on-primary-container'
                          : dark
                            ? 'text-inverse-on-surface hover:bg-surface-container-high/10'
                            : 'text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface'
                      }`
                    }
                  >
                    <Icon name={item.icon} />
                    <span className="text-body-md">{t(`nav.items.${item.key}`)}</span>
                  </NavLink>
                ))}
              </div>
            ))}
          </nav>
        </div>
        <div className={`flex items-center justify-between p-4 ${dark ? 'border-t border-outline/20' : 'bg-surface-container-low'}`}>
          <div className="flex items-center gap-2">
            <span className="h-2 w-2 animate-pulse rounded-full bg-primary-container" />
            <span className="text-label-sm">{t('shell.synced')}</span>
          </div>
          <span className="text-label-sm opacity-70">{brand.version}</span>
        </div>
      </aside>
      <div className="lg:pl-72">
        <header className="fixed left-0 right-0 top-0 z-30 flex h-16 items-center justify-between bg-surface-container-lowest/80 px-4 shadow-[0_1px_8px_rgba(0,0,0,0.04)] backdrop-blur-xl lg:left-72 lg:px-8">
          <div className="flex items-center gap-2">
            <button
              type="button"
              aria-label={t('shell.openMenu')}
              aria-controls="main-menu"
              aria-expanded={open}
              onClick={() => setOpen((v) => !v)}
              className="flex h-11 w-11 items-center justify-center rounded-lg text-on-surface-variant hover:bg-surface-container lg:hidden"
            >
              <Icon name="menu" className="text-[24px]" />
            </button>
            <span className="hidden text-headline-sm sm:inline">{brand.name}</span>
          </div>
          <div className="flex min-w-0 items-center gap-space-sm">
            {/* En móvil el espacio es del restaurante activo; la falta de conexión la avisa ConnectivityBanner. */}
            <div className={dark ? '' : 'hidden sm:block'}>
              <BackendStatus />
            </div>
            {!dark && <BranchSelector />}
            {dark ? <StaffMenu /> : <SessionMenu />}
          </div>
        </header>
        <main className="min-h-screen px-4 pb-8 pt-20 lg:px-8 lg:pt-24">
          <ConnectivityBanner />
          {!dark && <SubscriptionBanner />}
          {blocked ? (
            <section role="alert" className="mx-auto flex max-w-lg flex-col gap-space-md rounded-xl bg-surface-container-lowest p-space-xl text-center shadow-sm">
              <h1 className="text-headline-lg">{t('subscriptionPage.blockedTitle')}</h1>
              <p className="text-body-lg text-on-surface-variant">{t('subscriptionPage.blocked')}</p>
            </section>
          ) : (
            <Outlet />
          )}
        </main>
      </div>
    </div>
  )
}
