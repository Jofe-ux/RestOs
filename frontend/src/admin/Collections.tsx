import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router-dom'
import { apiSend } from '../api/client'
import { PageHeader, StatusChip } from '../components/ui'
import { PAGE_SIZE, STATUSES, url, type Payment, type Plan, type Policy, type Subscription, type TenantDetail } from './api'
import { useAction, useCan, usePlatform } from './hooks'
import { Requests } from './Requests'
import { Card, danger, input, Labeled, Loaded, Pager, plain, primary, row, SubscriptionChip } from './ui'

export function Collections() {
  const { t } = useTranslation()
  const [status, setStatus] = useState('')
  const [offset, setOffset] = useState(0)
  const query = usePlatform<Subscription[]>(`subscriptions/?status=${status}&offset=${offset}`)
  const policies = usePlatform<Policy[]>('billing-policies/')
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.collections')} />
      <Card title={t('admin.subscriptions.list')}>
        <Labeled label={t('admin.subscriptions.filter')}>
          <select
            className={input}
            value={status}
            onChange={(e) => {
              setStatus(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">{t('admin.subscriptions.all')}</option>
            {STATUSES.map((s) => <option key={s} value={s}>{t(`admin.status.${s}`)}</option>)}
          </select>
        </Labeled>
        <Loaded query={query}>
          {(subscriptions) => (
            <>
              {subscriptions.length === 0 && <p>{t('admin.empty')}</p>}
              <ul className="flex flex-col divide-y divide-outline-variant/40">
                {subscriptions.map((s) => (
                  <li key={s.id} className={row}>
                    <Link to={`/admin/collections/${s.id}`} className="min-h-[44px] min-w-[10rem] flex-1 py-space-sm text-headline-sm text-primary hover:underline">
                      <TenantName id={s.tenant_id} />
                    </Link>
                    <span className="text-body-sm text-on-surface-variant">{s.plan_name}</span>
                    <span className="text-body-sm tabular-nums">{t('admin.subscriptions.due', { date: s.current_period_end })}</span>
                    <SubscriptionChip status={s.status} />
                  </li>
                ))}
              </ul>
              <Pager offset={offset} count={subscriptions.length} size={PAGE_SIZE} onChange={setOffset} />
            </>
          )}
        </Loaded>
      </Card>
      <Requests />
      {policies.data?.filter((p) => p.is_default).map((p) => <PolicyForm key={p.id} policy={p} />)}
    </div>
  )
}

function TenantName({ id }: { id: string }) {
  const can = useCan()
  // Cobranza no tiene permiso para ver restaurantes: se identifica por su código.
  if (!can('platform.tenant.view')) return <>{id.slice(-8)}</>
  return <NamedTenant id={id} />
}

function NamedTenant({ id }: { id: string }) {
  const tenant = usePlatform<TenantDetail>(`tenants/${id}/`)
  return <>{tenant.data?.trade_name ?? '…'}</>
}

function PolicyForm({ policy }: { policy: Policy }) {
  const { t } = useTranslation()
  const can = useCan()
  const { run, busy, notice } = useAction()
  const [grace, setGrace] = useState(String(policy.grace_days))
  const [mode, setMode] = useState(policy.post_grace_mode)
  if (!can('platform.subscription.manage')) return null
  return (
    <Card title={t('admin.policy.title')}>
      {notice}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          void run(() => apiSend('PATCH', url(`billing-policies/${policy.id}/`), { grace_days: Number(grace), post_grace_mode: mode }), t('admin.saved'))
        }}
        className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3"
      >
        <Labeled label={t('admin.policy.grace')}>
          <input className={input} type="number" min={0} max={90} required value={grace} onChange={(e) => setGrace(e.target.value)} />
        </Labeled>
        <Labeled label={t('admin.policy.after')}>
          <select className={input} value={mode} onChange={(e) => setMode(e.target.value as Policy['post_grace_mode'])}>
            <option value="restricted">{t('admin.status.restricted')}</option>
            <option value="suspended">{t('admin.status.suspended')}</option>
          </select>
        </Labeled>
        <button type="submit" className={primary} disabled={busy}>{t('users.save')}</button>
      </form>
    </Card>
  )
}

export function SubscriptionPage() {
  const { id = '' } = useParams()
  const query = usePlatform<Subscription>(`subscriptions/${id}/`)
  return <Loaded query={query}>{(sub) => <SubscriptionContent sub={sub} />}</Loaded>
}

function SubscriptionContent({ sub }: { sub: Subscription }) {
  const { t } = useTranslation()
  const can = useCan()
  const { run, busy, notice } = useAction()
  const base = `subscriptions/${sub.id}/`
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader eyebrow={sub.plan_name} title={t('admin.subscriptions.title')} />
      {notice}
      <Card title={t('admin.tenants.summary')}>
        <div className={row}>
          <SubscriptionChip status={sub.status} />
          <span className="tabular-nums">{t('admin.subscriptions.due', { date: sub.current_period_end })}</span>
          {sub.grace_until && <span>{t('admin.subscriptions.graceUntil', { date: sub.grace_until })}</span>}
          {sub.status_reason && <span className="text-on-surface-variant">{sub.status_reason}</span>}
        </div>
        <Link to={`/admin/clients/${sub.tenant_id}`} className="min-h-[44px] self-start py-space-sm text-label-lg text-primary hover:underline">
          {t('admin.subscriptions.tenant')}
        </Link>
      </Card>
      <Payments sub={sub} run={run} busy={busy} />
      {can('platform.subscription.manage') && sub.status !== 'cancelled' && (
        <>
          <StatusActions sub={sub} run={run} busy={busy} />
          <PlanAndGrace sub={sub} base={base} run={run} busy={busy} />
        </>
      )}
    </div>
  )
}

type Runner = { run: (action: () => Promise<unknown>, done: string) => Promise<boolean>; busy: boolean }

const today = () => new Date().toLocaleDateString('en-CA') // AAAA-MM-DD local

function Payments({ sub, run, busy }: Runner & { sub: Subscription }) {
  const { t } = useTranslation()
  const can = useCan()
  const query = usePlatform<Payment[]>(`subscriptions/${sub.id}/payments/`)
  const empty = { amount: '', method: 'transfer', reference: '', paid_on: today() }
  const [form, setForm] = useState(empty)
  const [voiding, setVoiding] = useState<string | null>(null)
  const [reason, setReason] = useState('')

  async function register(event: FormEvent) {
    event.preventDefault()
    const body = { ...form, currency: sub.billing_currency }
    if (await run(() => apiSend('POST', url(`subscriptions/${sub.id}/payments/`), body), t('admin.payments.registered'))) setForm(empty)
  }

  async function annul(event: FormEvent, id: string) {
    event.preventDefault()
    if (await run(() => apiSend('POST', url(`payments/${id}/void/`), { reason }), t('admin.payments.voided'))) {
      setVoiding(null)
      setReason('')
    }
  }

  return (
    <Card title={t('admin.payments.title')}>
      <Loaded query={query}>
        {(payments) => (
          <ul className="flex flex-col divide-y divide-outline-variant/40">
            {payments.length === 0 && <li className="py-space-sm">{t('admin.payments.none')}</li>}
            {payments.map((p) => (
              <li key={p.id} aria-label={p.reference} className={row}>
                <span className="text-currency-display tabular-nums">{`${p.currency} ${p.amount}`}</span>
                <span className="min-w-[8rem] flex-1 text-body-sm">{`${t(`admin.methods.${p.method}`, p.method)} · ${p.reference} · ${p.paid_on} · ${p.period_start} → ${p.period_end}`}</span>
                {p.voided_at ? (
                  <StatusChip tone="bad">{`${t('admin.payments.annulled')}: ${p.void_reason}`}</StatusChip>
                ) : (
                  can('platform.payment.void') && (
                    <button type="button" className={danger} onClick={() => { setVoiding(p.id); setReason('') }}>{t('admin.payments.void')}</button>
                  )
                )}
                {voiding === p.id && (
                  <form onSubmit={(e) => void annul(e, p.id)} className="flex w-full flex-wrap items-end gap-space-sm">
                    <Labeled label={t('admin.reason')}>
                      <input className={input} required value={reason} onChange={(e) => setReason(e.target.value)} />
                    </Labeled>
                    <button type="submit" className={primary} disabled={busy}>{t('admin.payments.confirmVoid')}</button>
                    <button type="button" className={plain} onClick={() => setVoiding(null)}>{t('users.cancel')}</button>
                  </form>
                )}
              </li>
            ))}
          </ul>
        )}
      </Loaded>
      {can('platform.payment.register') && sub.status !== 'cancelled' && (
        <form aria-label={t('admin.payments.register')} onSubmit={(e) => void register(e)} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-2 xl:grid-cols-5">
          <Labeled label={t('admin.payments.amount', { currency: sub.billing_currency })}>
            <input className={input} type="number" min="0.01" step="0.01" required value={form.amount} onChange={(e) => setForm({ ...form, amount: e.target.value })} />
          </Labeled>
          <Labeled label={t('admin.payments.method')}>
            <select className={input} value={form.method} onChange={(e) => setForm({ ...form, method: e.target.value })}>
              {['transfer', 'qr', 'cash', 'other'].map((m) => <option key={m} value={m}>{t(`admin.methods.${m}`)}</option>)}
            </select>
          </Labeled>
          <Labeled label={t('admin.payments.reference')}>
            <input className={input} required value={form.reference} onChange={(e) => setForm({ ...form, reference: e.target.value })} />
          </Labeled>
          <Labeled label={t('admin.payments.date')}>
            <input className={input} type="date" required value={form.paid_on} onChange={(e) => setForm({ ...form, paid_on: e.target.value })} />
          </Labeled>
          <button type="submit" className={primary} disabled={busy}>{t('admin.payments.register')}</button>
        </form>
      )}
    </Card>
  )
}

function StatusActions({ sub, run, busy }: Runner & { sub: Subscription }) {
  const { t } = useTranslation()
  const [action, setAction] = useState<'suspend' | 'reactivate' | 'cancel' | null>(null)
  const [reason, setReason] = useState('')
  const options = sub.status === 'suspended' ? (['reactivate', 'cancel'] as const) : (['suspend', 'cancel'] as const)

  async function confirm(event: FormEvent) {
    event.preventDefault()
    if (action && (await run(() => apiSend('POST', url(`subscriptions/${sub.id}/${action}/`), { reason }), t('admin.saved')))) {
      setAction(null)
      setReason('')
    }
  }

  return (
    <Card title={t('admin.actions.title')}>
      <div className={row}>
        {options.map((o) => (
          <button key={o} type="button" className={o === 'reactivate' ? plain : danger} onClick={() => { setAction(o); setReason('') }}>
            {t(`admin.actions.${o}`)}
          </button>
        ))}
      </div>
      {action && (
        <form aria-label={t(`admin.actions.${action}`)} onSubmit={(e) => void confirm(e)} className="flex flex-col gap-space-sm">
          <p className="text-body-md">{t(`admin.actions.${action}Hint`)}</p>
          <Labeled label={t('admin.reason')}>
            <input className={input} required maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Labeled>
          <div className={row}>
            <button type="submit" className={primary} disabled={busy}>{t('admin.actions.confirm')}</button>
            <button type="button" className={plain} onClick={() => setAction(null)}>{t('users.cancel')}</button>
          </div>
        </form>
      )}
    </Card>
  )
}

function PlanAndGrace({ sub, base, run, busy }: Runner & { sub: Subscription; base: string }) {
  const { t } = useTranslation()
  const plans = usePlatform<Plan[]>('plans/')
  const [plan, setPlan] = useState('')
  const [days, setDays] = useState('7')
  const [reason, setReason] = useState('')
  const others = plans.data?.filter((p) => p.is_active && p.id !== sub.plan_id) ?? []
  const chosen = plan || others[0]?.id || ''
  return (
    <Card title={t('admin.actions.planAndGrace')}>
      {others.length > 0 && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void run(() => apiSend('POST', url(`${base}change-plan/`), { plan_id: chosen }), t('admin.saved'))
          }}
          className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3"
        >
          <Labeled label={t('admin.actions.newPlan')}>
            <select className={input} value={chosen} onChange={(e) => setPlan(e.target.value)}>
              {others.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Labeled>
          <button type="submit" className={primary} disabled={busy}>{t('admin.actions.changePlan')}</button>
        </form>
      )}
      {sub.status !== 'suspended' && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void run(() => apiSend('POST', url(`${base}grace-extension/`), { extra_days: Number(days), reason }), t('admin.saved')).then(() => setReason(''))
          }}
          className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3"
        >
          <Labeled label={t('admin.actions.extraDays')}>
            <input className={input} type="number" min={1} max={90} required value={days} onChange={(e) => setDays(e.target.value)} />
          </Labeled>
          <Labeled label={t('admin.actions.graceReason')}>
            <input className={input} required maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} />
          </Labeled>
          <button type="submit" className={primary} disabled={busy}>{t('admin.actions.extend')}</button>
        </form>
      )}
    </Card>
  )
}
