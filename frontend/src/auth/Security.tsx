import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, Navigate } from 'react-router-dom'
import { ApiError, apiGet, apiPost } from '../api/client'
import { AuthLayout } from './AuthLayout'
import { Field, FormError, PasswordField, SubmitButton } from './fields'
import { useMe } from './me'
import { SessionPending } from './SessionPending'
import { errorKey, useSession, useSessionActions } from './session'

interface Status {
  enabled: boolean
  recovery_left: number
}

const link = 'flex min-h-[44px] items-center text-label-lg text-primary hover:underline'
const grouped = (secret: string) => secret.replace(/(.{4})/g, '$1 ').trim()

/** Segundo factor de la propia cuenta: activar, ver códigos de respaldo una vez y desactivar. */
export function Security() {
  const { t } = useTranslation()
  const session = useSession()
  const client = useQueryClient()
  const { logout } = useSessionActions()
  const required = useMe().data?.mfa_enrollment_required
  const byPassword = session.data?.authenticated === true && session.data.via !== 'pin'
  const status = useQuery({ queryKey: ['mfa'], queryFn: () => apiGet<Status>('/api/v1/auth/mfa/'), enabled: byPassword, staleTime: 0 })
  const [setup, setSetup] = useState<{ secret: string; uri: string } | null>(null)
  const [codes, setCodes] = useState<string[] | null>(null)
  const [code, setCode] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (!session.data) return <SessionPending failed={session.isError} retry={() => void session.refetch()} />
  if (!byPassword) return <Navigate to="/ingresar" replace />

  async function run(action: () => Promise<void>) {
    setPending(true)
    setError(null)
    try {
      await action()
    } catch (cause) {
      const key = cause instanceof ApiError && cause.status === 400 ? 'security.invalid' : errorKey(cause)
      setError(t(key))
    } finally {
      setPending(false)
    }
  }

  const refresh = async () => {
    await client.invalidateQueries({ queryKey: ['me'] })
    await client.invalidateQueries({ queryKey: ['mfa'] })
  }

  const confirm = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      const result = await apiPost<{ recovery_codes: string[] }>('/api/v1/auth/mfa/confirm/', { code })
      setCodes(result.recovery_codes)
      setSetup(null)
      setCode('')
      await refresh()
    })
  }

  const regenerate = () => {
    void run(async () => {
      const result = await apiPost<{ recovery_codes: string[] }>('/api/v1/auth/mfa/recovery-codes/', { code })
      setCodes(result.recovery_codes)
      setCode('')
      await refresh()
    })
  }

  const disable = (event: FormEvent) => {
    event.preventDefault()
    void run(async () => {
      await apiPost('/api/v1/auth/mfa/disable/', { password, code })
      setPassword('')
      setCode('')
      await refresh()
    })
  }

  const enabled = status.data?.enabled
  return (
    <AuthLayout title={t('security.title')} description={t('security.description')}>
      {required && !codes && (
        <p role="alert" className="rounded-lg bg-secondary-fixed p-space-md text-body-md text-on-secondary-fixed-variant">
          {t('security.required')}
        </p>
      )}
      {error && <FormError message={error} />}

      {codes ? (
        <div className="flex flex-col gap-space-md">
          <p className="text-body-md">{t('security.recovery')}</p>
          <ul aria-label={t('security.recoveryList')} className="grid grid-cols-2 gap-space-xs rounded-lg bg-surface-container-low p-space-md font-mono text-body-lg">
            {codes.map((c) => <li key={c}>{c}</li>)}
          </ul>
          <button type="button" onClick={() => setCodes(null)} className="h-12 rounded-lg bg-primary text-label-lg text-on-primary">
            {t('security.saved')}
          </button>
        </div>
      ) : status.isError ? (
        <p role="alert">{t('auth.session.failed')}</p>
      ) : enabled === undefined ? (
        <p role="status">{t('auth.session.checking')}</p>
      ) : enabled ? (
        <form onSubmit={disable} className="flex flex-col gap-space-lg">
          <p role="status" className="text-body-lg">{t('security.enabled', { count: status.data!.recovery_left })}</p>
          <p className="text-body-md text-on-surface-variant">{t('security.regenerateHint')}</p>
          <button type="button" className={`${link} self-start`} disabled={pending || !code} onClick={regenerate}>
            {t('security.regenerate')}
          </button>
          <p className="text-body-md text-on-surface-variant">{t('security.disableHint')}</p>
          <PasswordField label={t('auth.password')} autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          <Field label={t('security.code')} icon="pin" autoComplete="one-time-code" required value={code} onChange={(e) => setCode(e.target.value)} />
          <SubmitButton pending={pending}>{t('security.disable')}</SubmitButton>
        </form>
      ) : setup ? (
        <form onSubmit={confirm} className="flex flex-col gap-space-lg">
          <p className="text-body-md">{t('security.scan')}</p>
          <code aria-label={t('security.secret')} className="break-all rounded-lg bg-surface-container-low p-space-md text-body-lg">
            {grouped(setup.secret)}
          </code>
          <a href={setup.uri} className={link}>{t('security.openApp')}</a>
          <Field label={t('security.code')} icon="pin" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={code} onChange={(e) => setCode(e.target.value)} />
          <SubmitButton pending={pending}>{t('security.confirm')}</SubmitButton>
        </form>
      ) : (
        <button
          type="button"
          disabled={pending}
          onClick={() => void run(async () => setSetup(await apiPost('/api/v1/auth/mfa/setup/')))}
          className="h-12 rounded-lg bg-primary text-label-lg text-on-primary disabled:opacity-60"
        >
          {t('security.start')}
        </button>
      )}

      <div className="flex flex-wrap justify-between gap-space-md">
        {session.data.current && !required && !codes && <Link to="/app" className={link}>{t('security.back')}</Link>}
        <button type="button" className={link} onClick={() => void logout()}>{t('auth.logout')}</button>
      </div>
    </AuthLayout>
  )
}
