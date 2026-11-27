import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { apiGet, apiPost } from '../api/client'
import { Card, plain, row } from '../admin/ui'
import { useMe } from '../auth/me'
import { useLiveEvents } from '../realtime/useLiveEvents'
import { PageHeader, StatusChip } from '../components/ui'

interface Item {
  id: string
  created_at: string
  title: string
  body: string
  severity: 'info' | 'warning' | 'critical'
  read: boolean
}

const TONE = { info: 'info', warning: 'warn', critical: 'bad' } as const

export function Notifications() {
  const { t } = useTranslation()
  const me = useMe().data
  const client = useQueryClient()
  const key = ['notifications', me?.membership_id]
  const query = useQuery({
    queryKey: key,
    queryFn: () => apiGet<{ unread: number; notifications: Item[] }>('/api/v1/notifications/'),
    enabled: Boolean(me),
    staleTime: 0,
    refetchInterval: 60_000, // respaldo si no hay conexión en vivo
  })
  const [failed, setFailed] = useState(false)
  // Un evento en vivo solo avisa: la lista se vuelve a pedir y el servidor decide qué se ve.
  useLiveEvents(() => void client.invalidateQueries({ queryKey: ['notifications'] }))

  async function markRead(id: string) {
    setFailed(false)
    try {
      await apiPost(`/api/v1/notifications/${id}/read/`)
      await client.invalidateQueries({ queryKey: key })
    } catch {
      setFailed(true)
    }
  }

  const items = query.data?.notifications ?? []

  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.notifications')} />
      <Card title={t('notifications.unread', { count: query.data?.unread ?? 0 })}>
        {(query.isError || failed) && <p role="alert">{t('users.loadError')}</p>}
        {query.data && items.length === 0 && <p>{t('notifications.empty')}</p>}
        <ul className="flex flex-col divide-y divide-outline-variant/40">
          {items.map((n) => (
            <li key={n.id} aria-label={n.title} className={row}>
              <StatusChip tone={TONE[n.severity]}>{t(`notifications.severity.${n.severity}`)}</StatusChip>
              <div className="min-w-[10rem] flex-1">
                <p className={n.read ? 'text-body-lg text-on-surface-variant' : 'text-headline-sm'}>{n.title}</p>
                {n.body && <p className="text-body-md text-on-surface-variant">{n.body}</p>}
                <time dateTime={n.created_at} className="text-body-sm text-on-surface-variant">
                  {new Date(n.created_at).toLocaleString('es-BO')}
                </time>
              </div>
              {!n.read && <button type="button" className={plain} onClick={() => void markRead(n.id)}>{t('notifications.markRead')}</button>}
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}
