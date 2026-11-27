import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ApiError, apiPost } from '../api/client'
import { AuthLayout } from './AuthLayout'
import { Field, FormError, PasswordField, SubmitButton } from './fields'
import { errorKey, useSessionActions } from './session'

const MIN_LENGTH = 12
const backLink = 'flex min-h-[44px] items-center text-label-lg text-primary hover:underline'

/** Pide el enlace de recuperación. La respuesta es la misma exista o no la cuenta. */
export function ForgotPassword() {
  const { t } = useTranslation()
  const [email, setEmail] = useState('')
  const [pending, setPending] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (pending) return
    setPending(true)
    setError(null)
    try {
      await apiPost('/api/v1/auth/password/forgot/', { email })
      setSent(true)
    } catch (cause) {
      setError(t(errorKey(cause)))
    } finally {
      setPending(false)
    }
  }

  return (
    <AuthLayout title={t('auth.forgot.title')} description={t('auth.forgot.description')}>
      {sent ? (
        <p role="status" className="rounded-lg bg-primary-fixed/40 p-space-md text-body-md text-on-primary-fixed-variant">
          {t('auth.forgot.sent')}
        </p>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-space-lg">
          {error && <FormError message={error} />}
          <Field label={t('auth.email')} icon="mail" type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} />
          <SubmitButton pending={pending}>{t('auth.forgot.submit')}</SubmitButton>
        </form>
      )}
      <Link to="/ingresar" className={backLink}>
        {t('auth.invitation.goToLogin')}
      </Link>
    </AuthLayout>
  )
}

/** Define la contraseña nueva con el token del fragmento (#token=…). Cierra todas las sesiones. */
export function ResetPassword() {
  const { t } = useTranslation()
  const location = useLocation()
  const navigate = useNavigate()
  const { logout } = useSessionActions()
  const fromLink = new URLSearchParams(location.hash.slice(1)).get('token')
  const [token] = useState(fromLink)
  const [password, setPassword] = useState('')
  const [repeat, setRepeat] = useState('')
  const [pending, setPending] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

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
      await apiPost('/api/v1/auth/password/reset/', { token, password })
      await logout()
      setDone(true)
    } catch (cause) {
      setError(t(cause instanceof ApiError && cause.code === 'invalid_recovery' ? 'auth.reset.invalid' : errorKey(cause)))
    } finally {
      setPending(false)
    }
  }

  const title = done ? 'auth.reset.doneTitle' : token ? 'auth.reset.title' : 'auth.reset.missingTitle'
  const description = done ? 'auth.reset.done' : token ? 'auth.reset.description' : 'auth.reset.missing'
  return (
    <AuthLayout title={t(title)} description={t(description)}>
      {!done && token && (
        <form onSubmit={submit} noValidate className="flex flex-col gap-space-lg">
          {error && <FormError message={error} />}
          <PasswordField label={t('auth.invitation.newPassword')} hint={t('auth.invitation.hint', { count: MIN_LENGTH })} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
          <PasswordField label={t('auth.invitation.repeat')} autoComplete="new-password" value={repeat} onChange={(e) => setRepeat(e.target.value)} />
          <SubmitButton pending={pending}>{t('auth.reset.submit')}</SubmitButton>
        </form>
      )}
      <Link to={done || token ? '/ingresar' : '/recuperar'} className={backLink}>
        {t(done || token ? 'auth.invitation.goToLogin' : 'auth.forgot.title')}
      </Link>
    </AuthLayout>
  )
}
