import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { apiSend } from '../api/client'
import { url } from './api'
import { useAction, useCan, usePlatform } from './hooks'
import { Card, danger, input, Labeled, Loaded, plain, primary, row } from './ui'

interface Report {
  id: string
  subscription_id: string
  amount: string
  currency: string
  paid_on: string
  reference: string
}

interface GraceRequest {
  id: string
  subscription_id: string
  reason: string
  applies_to_period_end: string
}

type Open = { id: string; action: 'approve' | 'reject' } | null

/** Cola de solicitudes de los restaurantes: pagos reportados y extensiones de gracia (F2). */
export function Requests() {
  const { t } = useTranslation()
  const can = useCan()
  const reports = usePlatform<Report[]>('payment-reports/')
  const requests = usePlatform<GraceRequest[]>('grace-requests/')
  const { run, busy, notice } = useAction()
  const [open, setOpen] = useState<Open>(null)
  const [value, setValue] = useState('')

  const start = (id: string, action: 'approve' | 'reject', initial = '') => {
    setOpen({ id, action })
    setValue(initial)
  }

  async function submit(event: FormEvent, path: string, body: object) {
    event.preventDefault()
    if (await run(() => apiSend('POST', url(path), body), t('admin.saved'))) setOpen(null)
  }

  const form = (label: string, path: string, body: object, type: 'text' | 'number') => (
    <form aria-label={label} onSubmit={(e) => void submit(e, path, body)} className="flex w-full flex-wrap items-end gap-space-sm">
      <Labeled label={label}>
        <input className={input} type={type} required min={1} max={type === 'number' ? 90 : undefined} value={value} onChange={(e) => setValue(e.target.value)} />
      </Labeled>
      <button type="submit" className={primary} disabled={busy}>{t('admin.actions.confirm')}</button>
      <button type="button" className={plain} onClick={() => setOpen(null)}>{t('users.cancel')}</button>
    </form>
  )

  return (
    <>
      {notice}
      <Card title={t('admin.requests.reports')}>
        <Loaded query={reports}>
          {(list) => (
            <ul className="flex flex-col divide-y divide-outline-variant/40">
              {list.length === 0 && <li className="py-space-sm">{t('admin.empty')}</li>}
              {list.map((r) => (
                <li key={r.id} aria-label={r.reference} className={row}>
                  <span className="tabular-nums">{`${r.currency} ${r.amount}`}</span>
                  <Link to={`/admin/collections/${r.subscription_id}`} className="min-w-[8rem] flex-1 text-body-sm text-primary hover:underline">
                    {`${r.reference} · ${r.paid_on}`}
                  </Link>
                  {can('platform.payment.register') && (
                    <>
                      <button type="button" className={plain} disabled={busy} onClick={() => void run(() => apiSend('POST', url(`payment-reports/${r.id}/verify/`), { method: 'transfer' }), t('admin.requests.verified'))}>
                        {t('admin.requests.verify')}
                      </button>
                      <button type="button" className={danger} onClick={() => start(r.id, 'reject')}>{t('admin.requests.reject')}</button>
                    </>
                  )}
                  {open?.id === r.id && form(t('admin.reason'), `payment-reports/${r.id}/reject/`, { reason: value }, 'text')}
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </Card>
      <Card title={t('admin.requests.grace')}>
        <Loaded query={requests}>
          {(list) => (
            <ul className="flex flex-col divide-y divide-outline-variant/40">
              {list.length === 0 && <li className="py-space-sm">{t('admin.empty')}</li>}
              {list.map((g) => (
                <li key={g.id} aria-label={g.reason} className={row}>
                  <Link to={`/admin/collections/${g.subscription_id}`} className="min-w-[8rem] flex-1 text-primary hover:underline">{g.reason}</Link>
                  <span className="text-body-sm">{t('admin.subscriptions.due', { date: g.applies_to_period_end })}</span>
                  {can('platform.subscription.manage') && (
                    <>
                      <button type="button" className={plain} onClick={() => start(g.id, 'approve', '7')}>{t('admin.requests.approve')}</button>
                      <button type="button" className={danger} onClick={() => start(g.id, 'reject')}>{t('admin.requests.reject')}</button>
                    </>
                  )}
                  {open?.id === g.id &&
                    (open.action === 'approve'
                      ? form(t('admin.actions.extraDays'), `grace-requests/${g.id}/approve/`, { extra_days: Number(value) }, 'number')
                      : form(t('admin.reason'), `grace-requests/${g.id}/reject/`, { reason: value }, 'text'))}
                </li>
              ))}
            </ul>
          )}
        </Loaded>
      </Card>
    </>
  )
}
