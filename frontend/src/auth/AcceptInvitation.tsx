import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { apiPost } from '../api/client'
import { AuthLayout } from './AuthLayout'
import { FormError, PasswordField, SubmitButton } from './fields'
import { errorKey, useSessionActions } from './session'

const MIN_LENGTH = 12

/** El token llega en el fragmento (#token=…): no viaja al servidor web ni queda en la barra de direcciones. */
export function AcceptInvitation() {
  const { t } = useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  const { logout } = useSessionActions()
  const fromLink = new URLSearchParams(location.hash.slice(1)).get('token')
  const [token] = useState(fromLink) // se conserva en memoria al limpiar la dirección
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState(false)

  useEffect(() => {
    if (fromLink) navigate({ pathname: location.pathname, hash: '' }, { replace: true })
  }, [fromLink, location.pathname, navigate])

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (pending || !token) return
    if (password.length < MIN_LENGTH) return setError(t('auth.invitation.tooShort', { count: MIN_LENGTH }))
    if (password !== repeat) return setError(t('auth.invitation.mismatch'))
    setPending(true)
    setError(null)
    try {
      await apiPost('/api/v1/auth/invitations/accept/', { token, password })
      await logout() // si había otra sesión en este navegador, se cierra antes de ingresar
      setDone(true)
    } catch (cause) {
      setError(t(errorKey(cause)))
    } finally {
      setPending(false)
    }
  }

  if (done || !token) {
    return (
      <AuthLayout
        title={t(done ? 'auth.invitation.doneTitle' : 'auth.invitation.missingTitle')}
        description={t(done ? 'auth.invitation.done' : 'auth.invitation.missing')}
      >
        <Link to="/ingresar" className="flex h-12 items-center justify-center rounded-lg bg-primary text-label-lg text-on-primary">
          {t('auth.invitation.goToLogin')}
        </Link>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title={t('auth.invitation.title')} description={t('auth.invitation.description')}>
      <form onSubmit={submit} noValidate className="flex flex-col gap-space-lg">
        {error && <FormError message={error} />}
        <PasswordField
          label={t('auth.invitation.newPassword')}
          hint={t('auth.invitation.hint', { count: MIN_LENGTH })}
          name="new-password"
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        <PasswordField
          label={t('auth.invitation.repeat')}
          name="repeat-password"
          autoComplete="new-password"
          value={repeat}
          onChange={(e) => setRepeat(e.target.value)}
        />
        <SubmitButton pending={pending}>{t('auth.invitation.submit')}</SubmitButton>
      </form>
      <p className="text-body-sm text-on-surface-variant">{t('auth.invitation.existingAccount')}</p>
    </AuthLayout>
  )
}
