import { useTranslation } from 'react-i18next'
import { Navigate } from 'react-router-dom'
import { staffNav } from '../shells/nav'
import { useStaff } from './staff'

/** Entrada de la consola: la primera pantalla que el rol puede usar. */
export function AdminHome() {
  const { t } = useTranslation()
  const staff = useStaff().data
  const first = staff ? staffNav(staff.permissions)[0]?.items[0] : undefined
  return first ? <Navigate to={first.path} replace /> : <p>{t('shell.nothingVisible')}</p>
}
