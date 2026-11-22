import { NavLink, Outlet } from 'react-router-dom'
import { useTranslation } from 'react-i18next'
import { brand } from '../brand'
import { BackendStatus } from '../components/BackendStatus'
import { Icon } from '../components/ui'
import type { NavGroup } from './nav'

interface ShellProps {
  groups: NavGroup[]
  variant: 'restaurant' | 'superadmin'
}

/**
 * Shell único por tipo de panel (A-11): sidebar agrupado + cabecera. El del restaurante es claro y el de
 * superadmin oscuro, como en los diseños de Stitch. Las entradas se ocultarán por permiso en la fase 2.
 */
export function Shell({ groups, variant }: ShellProps) {
  const { t } = useTranslation()
  const dark = variant === 'superadmin'
  const subtitle = dark ? t('shell.superadminSubtitle') : t('shell.restaurantSubtitle')
  return (
    <div className="min-h-screen bg-background text-on-surface" data-shell={variant}>
      <aside
        className={`fixed left-0 top-0 z-50 flex h-screen w-72 flex-col justify-between overflow-y-auto shadow-[0_1px_8px_rgba(0,0,0,0.04)] ${
          dark ? 'bg-inverse-surface text-inverse-on-surface' : 'bg-surface-container-lowest'
        }`}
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
            {groups.map((group) => (
              <div key={group.key} className="flex flex-col gap-1">
                <span className={`px-3 text-label-sm uppercase tracking-wider ${dark ? 'text-outline-variant' : 'text-outline'}`}>
                  {t(`nav.groups.${group.key}`)}
                </span>
                {group.items.map((item) => (
                  <NavLink
                    key={item.key}
                    to={item.path}
                    data-permission={item.permission}
                    data-module={item.module}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2 transition-colors ${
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
      <div className="pl-72">
        <header className="fixed left-72 right-0 top-0 z-40 flex h-16 items-center justify-between bg-surface-container-lowest/80 px-8 shadow-[0_1px_8px_rgba(0,0,0,0.04)] backdrop-blur-xl">
          <div className="flex items-center gap-4">
            <span className="text-headline-sm">{brand.name}</span>
          </div>
          <BackendStatus />
        </header>
        <main className="min-h-screen px-8 pb-8 pt-24">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
