import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import { PageHeader, StatCard } from '../components/ui'
import { restaurantNav, superadminNav } from '../shells/nav'

const allItems = [...restaurantNav, ...superadminNav].flatMap((g) => g.items.map((i) => ({ ...i, group: g.key })))

/** Pantalla provisional: la fase 0 solo construye los cimientos y los shells. */
export function Placeholder() {
  const { t } = useTranslation()
  const { pathname } = useLocation()
  const item = allItems.find((i) => i.path === pathname)
  const title = item ? t(`nav.items.${item.key}`) : 'RestoOS'
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader eyebrow={item ? t(`nav.groups.${item.group}`) : undefined} title={title} description={t('shell.phase0')} />
      <div className="grid grid-cols-1 gap-gutter md:grid-cols-3">
        <StatCard label="Módulo" value={item?.module ?? '—'} hint="Habilitado según el plan (fase 1)" />
        <StatCard label="Permiso" value={item ? [item.permission].flat().join(', ') : '—'} hint="Basta uno para ver la pantalla" />
        <StatCard label="Estado" value="Pendiente" hint="Diseño de referencia disponible" />
      </div>
    </div>
  )
}
