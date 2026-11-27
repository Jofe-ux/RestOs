import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useNavigate } from 'react-router-dom'
import { Icon } from '../components/ui'
import { AuthLayout } from './AuthLayout'
import { FormError } from './fields'
import { errorKey, useSession, useSessionActions } from './session'
import { SessionPending } from './SessionPending'

export function SelectRestaurant() {
  const { t } = useTranslation()
  const session = useSession()
  const navigate = useNavigate()
  const { select, logout } = useSessionActions()
  const [pending, setPending] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  if (!session.data) return <SessionPending failed={session.isError} retry={() => void session.refetch()} />
  if (!session.data.authenticated) return <Navigate to="/ingresar" replace />

  async function choose(membershipId: string) {
    setPending(membershipId)
    setError(null)
    try {
      await select(membershipId)
      navigate('/app/dashboard', { replace: true })
    } catch (cause) {
      setError(t(errorKey(cause)))
      setPending(null)
      void session.refetch()
    }
  }

  async function leave() {
    try {
      await logout()
      navigate('/ingresar', { replace: true })
    } catch (cause) {
      setError(t(errorKey(cause)))
    }
  }

  const { memberships, current } = session.data
  return (
    <AuthLayout title={t('auth.select.title')} description={t('auth.select.description')}>
      {error && <FormError message={error} />}
      {memberships.length === 0 ? (
        <p className="text-body-md text-on-surface-variant">{t('auth.select.empty')}</p>
      ) : (
        <ul className="flex flex-col gap-space-sm">
          {memberships.map((m) => (
            <li key={m.membership_id}>
              <button
                type="button"
                disabled={pending !== null}
                aria-current={current?.membership_id === m.membership_id ? 'true' : undefined}
                onClick={() => void choose(m.membership_id)}
                className="flex min-h-[56px] w-full items-center gap-space-md rounded-xl bg-surface-container-low px-space-lg py-space-sm text-left transition-colors hover:bg-surface-container disabled:opacity-60 aria-[current=true]:ring-2 aria-[current=true]:ring-primary-container"
              >
                <Icon name="store" className="text-[22px] text-primary" />
                <span className="min-w-0 flex-1 break-words text-headline-sm">{m.name}</span>
                <Icon
                  name={pending === m.membership_id ? 'progress_activity' : 'chevron_right'}
                  className={`text-[22px] text-outline ${pending === m.membership_id ? 'animate-spin' : ''}`}
                />
              </button>
            </li>
          ))}
        </ul>
      )}
      <button type="button" onClick={() => void leave()} className="min-h-[44px] self-start text-label-lg text-primary hover:underline">
        {t('auth.logout')}
      </button>
    </AuthLayout>
  )
}
