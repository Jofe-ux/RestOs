import { useTranslation } from 'react-i18next'
import { Navigate } from 'react-router-dom'
import { restaurantNav } from '../shells/nav'
import { useMe, visibleNav } from './me'

/** Entrada del panel: lleva a la primera pantalla que la persona puede ver. */
export function AppHome() {
  const { t } = useTranslation()
  const { data: me, isError } = useMe()
  if (isError) return <p role="alert">{t('auth.session.failed')}</p>
  if (!me) return <p role="status">{t('auth.session.checking')}</p>
  const first = visibleNav(restaurantNav, me)[0]?.items[0]
  return first ? <Navigate to={first.path} replace /> : <p className="text-body-lg">{t('shell.nothingVisible')}</p>
}
