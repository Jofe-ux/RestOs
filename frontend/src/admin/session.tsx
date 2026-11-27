import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, useNavigate } from 'react-router-dom'
import { ApiError, apiPost } from '../api/client'
import { AuthLayout } from '../auth/AuthLayout'
import { Field, FormError, PasswordField, SubmitButton } from '../auth/fields'
import { SessionPending } from '../auth/SessionPending'
import { Icon } from '../components/ui'
import { url, type Staff } from './api'
import { STAFF_KEY, useStaff } from './staff'

export function RequireStaff({ children }: { children: ReactNode }) {
  const staff = useStaff()
  if (staff.data === undefined) return <SessionPending failed={staff.isError} retry={() => void staff.refetch()} />
  if (staff.data === null) return <Navigate to="/admin/ingresar" replace />
  return <>{children}</>
}

export function PlatformLogin() {
  const { t } = useTranslation()
  const client = useQueryClient()
  const navigate = useNavigate()
  const staff = useStaff()
  const [form, setForm] = useState({ email: '', password: '', code: '' })
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  if (staff.data) return <Navigate to="/admin" replace />

  async function submit(event: FormEvent) {
    event.preventDefault()
    if (pending) return
    setPending(true)
    setError(null)
    try {
      const me = await apiPost<Staff>(url('auth/login/'), form)
      client.clear() // nada de una sesión anterior queda en memoria
      client.setQueryData(STAFF_KEY, me)
      navigate('/admin', { replace: true })
    } catch (cause) {
      setForm((f) => ({ ...f, password: '', code: '' }))
      const status = cause instanceof ApiError ? cause.status : 0
      setError(t(status === 401 ? 'admin.login.invalid' : status === 429 ? 'auth.errors.throttled' : 'auth.errors.generic'))
      setPending(false)
    }
  }

  const set = (key: keyof typeof form) => (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value })
  return (
    <AuthLayout title={t('admin.login.title')} description={t('admin.login.description')}>
      <form onSubmit={submit} className="flex flex-col gap-space-lg">
        {error && <FormError message={error} />}
        <Field label={t('auth.email')} icon="mail" type="email" autoComplete="username" required value={form.email} onChange={set('email')} />
        <PasswordField label={t('auth.password')} autoComplete="current-password" required value={form.password} onChange={set('password')} />
        <Field label={t('auth.login.code')} icon="pin" inputMode="numeric" autoComplete="one-time-code" maxLength={6} required value={form.code} onChange={set('code')} />
        <SubmitButton pending={pending}>{t('auth.login.submit')}</SubmitButton>
      </form>
    </AuthLayout>
  )
}

export function StaffMenu() {
  const { t } = useTranslation()
  const client = useQueryClient()
  const navigate = useNavigate()
  const staff = useStaff().data
  const [failed, setFailed] = useState(false)
  if (!staff) return null

  async function leave() {
    setFailed(false)
    try {
      await apiPost(url('auth/logout/'))
    } catch (error) {
      if (!(error instanceof ApiError && (error.status === 401 || error.status === 403))) return setFailed(true)
    }
    client.clear()
    navigate('/admin/ingresar', { replace: true })
  }

  return (
    <div className="flex min-w-0 items-center gap-space-xs">
      <span className="hidden max-w-[16rem] truncate text-label-lg sm:inline" title={staff.email}>
        {staff.email}
      </span>
      <button type="button" aria-label={t('auth.logout')} title={t('auth.logout')} onClick={() => void leave()} className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg text-on-surface-variant hover:bg-surface-container">
        <Icon name="logout" className="text-[22px]" />
      </button>
      {failed && <span role="alert" className="text-body-sm text-error">{t('auth.errors.generic')}</span>}
    </div>
  )
}
