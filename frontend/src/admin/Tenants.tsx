import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { apiSend } from '../api/client'
import { PageHeader, StatusChip } from '../components/ui'
import { LIMIT_KEYS, PAGE_SIZE, url, type ModuleInfo, type Plan, type Tenant, type TenantDetail } from './api'
import { useAction, useCan, usePlatform } from './hooks'
import { Card, input, Labeled, Loaded, Pager, plain, primary, row, SubscriptionChip } from './ui'

export function Tenants() {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const query = usePlatform<Tenant[]>(`tenants/?q=${encodeURIComponent(search)}&offset=${offset}`)
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.clients')} />
      <Card title={t('admin.tenants.list')}>
        <Labeled label={t('admin.tenants.search')}>
          <input
            className={input}
            type="search"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setOffset(0)
            }}
          />
        </Labeled>
        <Loaded query={query}>
          {(tenants) => (
            <>
              {tenants.length === 0 && <p>{t('admin.empty')}</p>}
              <ul className="flex flex-col divide-y divide-outline-variant/40">
                {tenants.map((tenant) => (
                  <li key={tenant.id} aria-label={tenant.trade_name} className={row}>
                    <Link to={`/admin/clients/${tenant.id}`} className="min-h-[44px] min-w-[10rem] flex-1 break-words py-space-sm text-headline-sm text-primary hover:underline">
                      {tenant.trade_name}
                    </Link>
                    <span className="text-body-sm text-on-surface-variant">{tenant.subscription?.plan_name}</span>
                    <SubscriptionChip status={tenant.subscription?.status} />
                  </li>
                ))}
              </ul>
              <Pager offset={offset} count={tenants.length} size={PAGE_SIZE} onChange={setOffset} />
            </>
          )}
        </Loaded>
      </Card>
    </div>
  )
}

export function TenantPage() {
  const { id = '' } = useParams()
  const query = usePlatform<TenantDetail>(`tenants/${id}/`)
  const modules = usePlatform<ModuleInfo[]>('modules/')
  return (
    <Loaded query={query}>
      {(tenant) => <TenantContent tenant={tenant} catalog={modules.data ?? []} />}
    </Loaded>
  )
}

function TenantContent({ tenant, catalog }: { tenant: TenantDetail; catalog: ModuleInfo[] }) {
  const { t } = useTranslation()
  const can = useCan()
  const { run, busy, notice } = useAction()
  const manage = can('platform.tenant.manage')
  const [limits, setLimits] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries(tenant.limit_overrides).map(([key, value]) => [key, value === null ? '' : String(value)])),
  )
  const base = `tenants/${tenant.id}/`
  const sub = tenant.subscription

  function saveLimits(event: FormEvent) {
    event.preventDefault()
    // Un campo vacío significa «sin sobrescritura»: vuelve a regir el plan.
    const body = Object.fromEntries(Object.entries(limits).filter(([, v]) => v !== '').map(([k, v]) => [k, Number(v)]))
    void run(() => apiSend('PUT', url(`${base}limits/`), { limits: body }), t('admin.saved'))
  }

  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader eyebrow={tenant.slug} title={tenant.trade_name} />
      {notice}
      <Card title={t('admin.tenants.summary')}>
        <div className={row}>
          <SubscriptionChip status={sub?.status} />
          <span>{sub ? `${sub.plan_name} · ${t('admin.subscriptions.due', { date: sub.current_period_end })}` : ''}</span>
          <span className="text-on-surface-variant">{`${tenant.currency} · ${tenant.timezone}`}</span>
        </div>
        <div className={row}>
          <span>{t('admin.tenants.invitation')}</span>
          <StatusChip tone={tenant.provisioning_status === 'completed' ? 'ok' : 'warn'}>
            {t(`admin.provisioning.${tenant.provisioning_status ?? 'none'}`)}
          </StatusChip>
          {manage && tenant.provisioning_status && (
            <button type="button" className={plain} disabled={busy} onClick={() => void run(() => apiSend('POST', url(`${base}invitation/`)), t('users.resent'))}>
              {t('users.resend')}
            </button>
          )}
        </div>
        {sub && can('platform.subscription.view') && (
          <Link to={`/admin/collections/${sub.id}`} className="min-h-[44px] self-start py-space-sm text-label-lg text-primary hover:underline">
            {t('admin.tenants.billing')}
          </Link>
        )}
      </Card>

      <Card title={t('admin.tenants.modules')}>
        <ul className="grid grid-cols-1 gap-x-space-xl sm:grid-cols-2">
          {catalog.filter((m) => !m.is_core).map((module) => {
            const enabled = tenant.modules.includes(module.code)
            return (
              <li key={module.code} className="flex min-h-[44px] items-center gap-space-sm">
                <input
                  id={`module-${module.code}`}
                  type="checkbox"
                  className="h-5 w-5 accent-primary"
                  checked={enabled}
                  disabled={!manage || busy}
                  onChange={() => void run(() => apiSend(enabled ? 'DELETE' : 'PUT', url(`${base}modules/${module.code}/`)), t('admin.saved'))}
                />
                <label htmlFor={`module-${module.code}`}>{module.name}</label>
              </li>
            )
          })}
        </ul>
      </Card>

      {manage && (
        <Card title={t('admin.tenants.limits')}>
          <p className="text-body-sm text-on-surface-variant">{t('admin.tenants.limitsHint')}</p>
          <form onSubmit={saveLimits} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3">
            {LIMIT_KEYS.map((key) => (
              <Labeled key={key} label={t(`admin.limits.${key}`)}>
                <input className={input} type="number" min={0} value={limits[key] ?? ''} onChange={(e) => setLimits({ ...limits, [key]: e.target.value })} />
              </Labeled>
            ))}
            <button type="submit" className={primary} disabled={busy}>{t('users.save')}</button>
          </form>
        </Card>
      )}
    </div>
  )
}

const slugify = (text: string) =>
  text
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 50)

export function Onboarding() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const plans = usePlatform<Plan[]>('plans/')
  const { run, busy, notice } = useAction()
  // La misma clave en cada reintento: repetir el envío no duplica el restaurante.
  const [key, setKey] = useState(() => crypto.randomUUID())
  const [slug, setSlug] = useState<string | null>(null)
  const [form, setForm] = useState({ trade_name: '', plan_id: '', admin_name: '', admin_email: '', branch_name: 'Principal', trial: true })
  const active = plans.data?.filter((p) => p.is_active) ?? []
  const planId = form.plan_id || active[0]?.id || ''
  const finalSlug = slug ?? slugify(form.trade_name)

  function change(patch: Partial<typeof form>) {
    setForm({ ...form, ...patch })
    setKey(crypto.randomUUID()) // otros datos = otra solicitud
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    let created = ''
    const ok = await run(async () => {
      const result = await apiSend<{ tenant_id: string }>(
        'POST', url('tenants/'), { ...form, plan_id: planId, slug: finalSlug }, { 'Idempotency-Key': key },
      )
      created = result.tenant_id
    }, '')
    if (ok) navigate(`/admin/clients/${created}`)
  }

  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.onboarding')} description={t('admin.onboarding.description')} />
      <Card title={t('admin.onboarding.data')}>
        {notice}
        {plans.data && active.length === 0 && <p role="alert">{t('admin.onboarding.noPlans')}</p>}
        <form onSubmit={(e) => void submit(e)} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-2">
          <Labeled label={t('admin.onboarding.name')}>
            <input className={input} required value={form.trade_name} onChange={(e) => change({ trade_name: e.target.value })} />
          </Labeled>
          <Labeled label={t('admin.onboarding.slug')}>
            <input
              className={input}
              required
              pattern="[a-z0-9_\-]+"
              value={finalSlug}
              onChange={(e) => {
                setSlug(e.target.value)
                setKey(crypto.randomUUID())
              }}
            />
          </Labeled>
          <Labeled label={t('admin.onboarding.plan')}>
            <select className={input} value={planId} onChange={(e) => change({ plan_id: e.target.value })}>
              {active.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </Labeled>
          <Labeled label={t('admin.onboarding.branch')}>
            <input className={input} required value={form.branch_name} onChange={(e) => change({ branch_name: e.target.value })} />
          </Labeled>
          <Labeled label={t('admin.onboarding.owner')}>
            <input className={input} required value={form.admin_name} onChange={(e) => change({ admin_name: e.target.value })} />
          </Labeled>
          <Labeled label={t('admin.onboarding.email')}>
            <input className={input} type="email" required value={form.admin_email} onChange={(e) => change({ admin_email: e.target.value })} />
          </Labeled>
          <label className="flex min-h-[44px] items-center gap-space-sm">
            <input type="checkbox" className="h-5 w-5 accent-primary" checked={form.trial} onChange={(e) => change({ trial: e.target.checked })} />
            {t('admin.onboarding.trial')}
          </label>
          <button type="submit" className={primary} disabled={busy || !planId}>{t('admin.onboarding.submit')}</button>
        </form>
      </Card>
    </div>
  )
}
