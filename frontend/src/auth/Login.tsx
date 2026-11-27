import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate } from 'react-router-dom'
import { ApiError } from '../api/client'
import { AuthLayout } from './AuthLayout'
import { Field, FormError, PasswordField, SubmitButton } from './fields'
import { errorKey, useSession, useSessionActions } from './session'

export function Login() {
  const { t } = useTranslation()
  const session = useSession()
  const { login } = useSessionActions()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [needsCode, setNeedsCode] = useState(false)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (session.data?.current) return <Navigate to="/app" replace />
  if (session.data?.authenticated) return <Navigate to="/ingresar/restaurante" replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (pending) return
    setPending(true)
    setError(null)
    try {
      await login(email, password, code) // la redirección la decide el nuevo estado de sesión
    } catch (cause) {
      const failure = cause instanceof ApiError ? cause.code : ''
      setCode('')
      if (failure === 'mfa_required') {
        setNeedsCode(true) // la contraseña era correcta: se conserva para enviarla con el código
        return
      }
      if (failure !== 'mfa_invalid') {
        setPassword('')
        setNeedsCode(false)
      }
      setError(t(errorKey(cause)))
    } finally {
      setPending(false)
    }
  }

  return (
    <AuthLayout title={t('auth.login.title')} description={t('auth.login.description')}>
      <form onSubmit={submit} className="flex flex-col gap-space-lg">
        {error && <FormError message={error} />}
        <Field
          label={t('auth.email')}
          icon="mail"
          type="email"
          name="email"
          autoComplete="username"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <PasswordField
          label={t('auth.password')}
          name="password"
          autoComplete="current-password"
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {needsCode && (
          <Field
            label={t('auth.login.code')}
            hint={t('auth.login.codeHint')}
            icon="pin"
            name="code"
            autoComplete="one-time-code"
            autoFocus
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
        )}
        <Link to="/recuperar" className="self-end text-label-md text-primary hover:underline">
          {t('auth.login.forgot')}
        </Link>
        <SubmitButton pending={pending}>{t('auth.login.submit')}</SubmitButton>
      </form>
      <p className="text-body-sm text-on-surface-variant">{t('auth.login.invitationHint')}</p>
      <Link to="/terminal" className="flex min-h-[44px] items-center text-label-lg text-primary hover:underline">
        {t('auth.login.terminal')}
      </Link>
    </AuthLayout>
  )
}
