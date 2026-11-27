import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError, apiGet } from '../api/client'
import { url } from './api'
import { useStaff } from './staff'

/** El servidor decide; esto solo evita ofrecer lo que va a rechazar. */
export function useCan() {
  const permissions = useStaff().data?.permissions ?? []
  return (permission: string) => permissions.includes(permission)
}

export function usePlatform<T>(path: string) {
  return useQuery({ queryKey: ['platform', path], queryFn: () => apiGet<T>(url(path)), staleTime: 0 })
}

/** Ejecuta una acción, muestra su resultado y recarga los datos de plataforma. */
export function useAction() {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)

  async function run(action: () => Promise<unknown>, done: string): Promise<boolean> {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ ok: true, text: done })
      await client.invalidateQueries({ queryKey: ['platform'] })
      return true
    } catch (error) {
      const api = error instanceof ApiError ? error : null
      if (api?.status === 401) await client.invalidateQueries({ queryKey: ['staff'] })
      const text = api?.status === 403 ? t('users.forbidden') : api?.detail || t('auth.errors.generic')
      setMessage({ ok: false, text })
      return false
    } finally {
      setBusy(false)
    }
  }

  const notice = message && (
    <p role={message.ok ? 'status' : 'alert'} className={message.ok ? 'text-primary' : 'text-error'}>
      {message.text}
    </p>
  )
  return { run, busy, notice }
}
