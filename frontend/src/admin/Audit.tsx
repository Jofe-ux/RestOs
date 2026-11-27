import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { PageHeader } from '../components/ui'
import { PAGE_SIZE, type AuditEntry } from './api'
import { usePlatform } from './hooks'
import { Card, Loaded, Pager, row } from './ui'

export function Audit() {
  const { t } = useTranslation()
  const [offset, setOffset] = useState(0)
  const query = usePlatform<AuditEntry[]>(`audit/?offset=${offset}`)
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.globalAudit')} />
      <Card title={t('admin.audit.list')}>
        <Loaded query={query}>
          {(entries) => (
            <>
              {entries.length === 0 && <p>{t('admin.empty')}</p>}
              <ul className="flex flex-col divide-y divide-outline-variant/40">
                {entries.map((e) => (
                  <li key={e.id} className={row}>
                    <time dateTime={e.created_at} className="text-body-sm tabular-nums text-on-surface-variant">
                      {new Date(e.created_at).toLocaleString('es-BO')}
                    </time>
                    <span className="font-mono text-body-md">{e.action}</span>
                    <span className="min-w-[8rem] flex-1 break-all text-body-sm">{e.actor}</span>
                    {e.reason && <span className="text-body-sm text-on-surface-variant">{e.reason}</span>}
                  </li>
                ))}
              </ul>
              <Pager offset={offset} count={entries.length} size={PAGE_SIZE} onChange={setOffset} />
            </>
          )}
        </Loaded>
      </Card>
    </div>
  )
}
