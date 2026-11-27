import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { Icon } from '../components/ui'
import { useSession, useSessionActions } from './session'

/** Restaurante activo, cambio de restaurante y cierre de sesión en la cabecera del panel. */
export function SessionMenu() {
  const { t } = useTranslation()
  const session = useSession()
  const navigate = useNavigate()
  const { logout } = useSessionActions()
  const [failed, setFailed] = useState(false)
  const current = session.data?.current
  if (!current) return null

  async function leave() {
    setFailed(false)
    try {
      const backTo = session.data?.via === 'pin' ? '/terminal' : '/ingresar'
      await logout()
      navigate(backTo, { replace: true })
    } catch {
      setFailed(true) // la sesión sigue abierta: hay que decirlo
    }
  }

  const several = (session.data?.memberships.length ?? 0) > 1
  return (
    <div className="flex min-w-0 items-center gap-space-xs">
      <span className="max-w-[13rem] truncate text-label-lg sm:max-w-[16rem]" title={current.name}>
        {current.name}
      </span>
      {several && (
        <Link
          to="/ingresar/restaurante"
          aria-label={t('auth.changeRestaurant')}
          title={t('auth.changeRestaurant')}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-on-surface-variant hover:bg-surface-container"
        >
          <Icon name="swap_horiz" className="text-[22px]" />
        </Link>
      )}
      {session.data?.via !== 'pin' && (
        <Link
          to="/seguridad"
          aria-label={t('security.title')}
          title={t('security.title')}
          className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-on-surface-variant hover:bg-surface-container"
        >
          <Icon name="shield_lock" className="text-[22px]" />
        </Link>
      )}
      <button
        type="button"
        aria-label={t('auth.logout')}
        title={t('auth.logout')}
        onClick={() => void leave()}
        className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-on-surface-variant hover:bg-surface-container"
      >
        <Icon name="logout" className="text-[22px]" />
      </button>
      {failed && (
        <span role="alert" className="text-body-sm text-error">
          {t('auth.errors.generic')}
        </span>
      )}
    </div>
  )
}
