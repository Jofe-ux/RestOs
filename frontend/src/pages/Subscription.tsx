import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError, apiGet, apiPost } from '../api/client'
import { Card, input, Labeled, primary, row, SubscriptionChip } from '../admin/ui'
import { useMe } from '../auth/me'
import { PageHeader, StatusChip } from '../components/ui'

interface Report {
  id: string
  amount: string
  currency: string
  paid_on: string
  reference: string
  status: 'pending' | 'verified' | 'rejected'
  resolution_note: string
}

interface Extension {
  id: string
  reason: string
  status: 'pending' | 'approved' | 'rejected'
  extra_days: number
}

interface Own {
  status: string | null
  plan_name: string | null
  current_period_end: string | null
  grace_until: string | null
  payment_reports: Report[]
  grace_extensions: Extension[]
}

const TONE = { pending: 'warn', verified: 'ok', approved: 'ok', rejected: 'bad' } as const
const today = () => new Date().toLocaleDateString('en-CA')

/** «Mi suscripción» y portal restringido (pantallas #6 a #10): estado, reporte de pago y extensión de gracia. */
export function MySubscription() {
  const { t } = useTranslation()
  const me = useMe().data
  const allowed = me?.permissions.includes('core.subscription.view') ?? false
  const client = useQueryClient()
  const key = ['own-subscription', me?.membership_id]
  const query = useQuery({ queryKey: key, queryFn: () => apiGet<Own>('/api/v1/subscription/'), enabled: allowed, staleTime: 0 })
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)
  const [report, setReport] = useState(() => ({ amount: '', currency: 'BOB', paid_on: today(), reference: '' }))
  const [reason, setReason] = useState('')

  if (!me) return <p role="status">{t('admin.loading')}</p>
  if (!allowed) return <p role="alert">{t('subscriptionPage.forbidden')}</p>

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ ok: true, text: done })
      await client.invalidateQueries({ queryKey: key })
      return true
    } catch (error) {
      const api = error instanceof ApiError ? error : null
      setMessage({ ok: false, text: api?.detail || t('auth.errors.generic') })
      return false
    } finally {
      setBusy(false)
    }
  }

  async function sendReport(event: FormEvent) {
    event.preventDefault()
    if (await run(() => apiPost('/api/v1/subscription/payment-reports/', report), t('subscriptionPage.reported'))) {
      setReport({ ...report, amount: '', reference: '' })
    }
  }

  async function askExtension(event: FormEvent) {
    event.preventDefault()
    if (await run(() => apiPost('/api/v1/subscription/grace-extensions/', { reason }), t('subscriptionPage.requested'))) setReason('')
  }

  const data = query.data
  const open = data?.status && data.status !== 'cancelled'
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.subscription')} />
      {message && (
        <p role={message.ok ? 'status' : 'alert'} className={message.ok ? 'text-primary' : 'text-error'}>
          {message.text}
        </p>
      )}
      {query.isError && <p role="alert">{t('users.loadError')}</p>}
      {!data && !query.isError && <p role="status">{t('admin.loading')}</p>}
      {data && (
        <>
          <Card title={t('admin.tenants.summary')}>
            <div className={row}>
              <SubscriptionChip status={data.status ?? undefined} />
              <span>{data.plan_name}</span>
              {data.current_period_end && <span className="tabular-nums">{t('admin.subscriptions.due', { date: data.current_period_end })}</span>}
              {data.grace_until && <span>{t('admin.subscriptions.graceUntil', { date: data.grace_until })}</span>}
            </div>
          </Card>

          <Card title={t('subscriptionPage.report')}>
            <p className="text-body-sm text-on-surface-variant">{t('subscriptionPage.reportHint')}</p>
            {open && (
              <form aria-label={t('subscriptionPage.report')} onSubmit={(e) => void sendReport(e)} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-2 xl:grid-cols-5">
                <Labeled label={t('subscriptionPage.amount')}>
                  <input className={input} type="number" min="0.01" step="0.01" required value={report.amount} onChange={(e) => setReport({ ...report, amount: e.target.value })} />
                </Labeled>
                <Labeled label={t('admin.plans.currency')}>
                  <input className={input} required pattern="[A-Z]{3}" maxLength={3} value={report.currency} onChange={(e) => setReport({ ...report, currency: e.target.value.toUpperCase() })} />
                </Labeled>
                <Labeled label={t('admin.payments.date')}>
                  <input className={input} type="date" required value={report.paid_on} onChange={(e) => setReport({ ...report, paid_on: e.target.value })} />
                </Labeled>
                <Labeled label={t('admin.payments.reference')}>
                  <input className={input} required maxLength={120} value={report.reference} onChange={(e) => setReport({ ...report, reference: e.target.value })} />
                </Labeled>
                <button type="submit" className={primary} disabled={busy}>{t('subscriptionPage.send')}</button>
              </form>
            )}
            <ul className="flex flex-col divide-y divide-outline-variant/40">
              {data.payment_reports.map((r) => (
                <li key={r.id} aria-label={r.reference} className={row}>
                  <span className="tabular-nums">{`${r.currency} ${r.amount}`}</span>
                  <span className="min-w-[8rem] flex-1 text-body-sm">{`${r.reference} · ${r.paid_on}${r.resolution_note ? ` · ${r.resolution_note}` : ''}`}</span>
                  <StatusChip tone={TONE[r.status]}>{t(`subscriptionPage.state.${r.status}`)}</StatusChip>
                </li>
              ))}
            </ul>
          </Card>

          <Card title={t('subscriptionPage.extension')}>
            {open && data.status !== 'suspended' && (
              <form aria-label={t('subscriptionPage.extension')} onSubmit={(e) => void askExtension(e)} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3">
                <div className="sm:col-span-2">
                  <Labeled label={t('admin.reason')}>
                    <input className={input} required minLength={5} maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
                  </Labeled>
                </div>
                <button type="submit" className={primary} disabled={busy}>{t('subscriptionPage.ask')}</button>
              </form>
            )}
            <ul className="flex flex-col divide-y divide-outline-variant/40">
              {data.grace_extensions.map((g) => (
                <li key={g.id} className={row}>
                  <span className="min-w-[8rem] flex-1">{g.reason}</span>
                  {g.status === 'approved' && <span className="text-body-sm">{t('subscriptionPage.days', { count: g.extra_days })}</span>}
                  <StatusChip tone={TONE[g.status]}>{t(`subscriptionPage.state.${g.status}`)}</StatusChip>
                </li>
              ))}
            </ul>
          </Card>
        </>
      )}
    </div>
  )
}
