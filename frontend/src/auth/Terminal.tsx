import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError, apiGet, apiPost } from '../api/client'
import { PinPad } from '../components/PinPad'
import { AuthLayout } from './AuthLayout'
import { FormError } from './fields'
import { SessionPending } from './SessionPending'
import { useSessionActions } from './session'

interface Member {
  membership_id: string
  name: string
}

interface TerminalInfo {
  name: string
  branch_name: string
  members: Member[]
}

const KNOWN = ['invalid_pin', 'pin_locked', 'pin_blocked', 'terminal_locked']

const initials = (name: string) =>
  name
    .split(/\s+/)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('')

/** Pantalla de PIN de un equipo vinculado (diseño «acceso_login_pin_restoos»). */
export function Terminal() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { reload } = useSessionActions()
  const info = useQuery({ queryKey: ['terminal'], queryFn: () => apiGet<TerminalInfo>('/api/v1/terminal/'), retry: false, staleTime: 0 })
  const [chosen, setChosen] = useState<Member | null>(null)
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | undefined>()

  if (info.error instanceof ApiError && info.error.status === 403) {
    return (
      <AuthLayout title={t('terminal.unknownTitle')} description={t('terminal.unknown')}>
        <Link to="/ingresar" className="flex h-12 items-center justify-center rounded-lg bg-primary text-label-lg text-on-primary">
          {t('terminal.goToLogin')}
        </Link>
      </AuthLayout>
    )
  }
  if (!info.data) return <SessionPending failed={info.isError} retry={() => void info.refetch()} />

  async function enter(pin: string) {
    if (!chosen || pending) return
    setPending(true)
    setError(undefined)
    try {
      await apiPost('/api/v1/terminal/login/', { membership_id: chosen.membership_id, pin })
      await reload()
      navigate('/app', { replace: true })
    } catch (cause) {
      const code = cause instanceof ApiError ? cause.code : ''
      const minutes = cause instanceof ApiError && cause.retryAfter ? Math.ceil(cause.retryAfter / 60) : 0
      setError(KNOWN.includes(code) ? t(`terminal.errors.${code}`, { minutes }) : t('auth.errors.generic'))
      setPending(false)
    }
  }

  const { name, branch_name: branch, members } = info.data
  return (
    <AuthLayout title={t('terminal.title')} description={`${name} • ${branch}`}>
      {members.length === 0 && <p className="text-body-md text-on-surface-variant">{t('terminal.empty')}</p>}
      {!chosen && members.length > 0 && (
        <>
          <p className="text-label-lg">{t('terminal.choose')}</p>
          <ul className="grid grid-cols-3 gap-space-sm">
            {members.map((m) => (
              <li key={m.membership_id}>
                <button
                  type="button"
                  onClick={() => {
                    setChosen(m)
                    setError(undefined)
                  }}
                  className="flex w-full flex-col items-center gap-1 rounded-xl p-space-sm hover:bg-surface-container-low"
                >
                  <span aria-hidden="true" className="flex h-12 w-12 items-center justify-center rounded-full bg-primary text-label-lg text-on-primary">
                    {initials(m.name)}
                  </span>
                  <span className="w-full break-words text-center text-label-md">{m.name}</span>
                </button>
              </li>
            ))}
          </ul>
        </>
      )}
      {chosen && (
        <div className="flex flex-col items-center gap-space-md">
          <p className="text-headline-sm">{chosen.name}</p>
          {error && <FormError message={error} />}
          <PinPad key={chosen.membership_id} length={6} minLength={4} disabled={pending} onComplete={(pin) => void enter(pin)} />
          <button type="button" onClick={() => setChosen(null)} className="min-h-[44px] text-label-lg text-primary hover:underline">
            {t('terminal.back')}
          </button>
        </div>
      )}
      <Link to="/ingresar" className="self-start text-body-sm text-on-surface-variant hover:underline">
        {t('terminal.goToLogin')}
      </Link>
    </AuthLayout>
  )
}
