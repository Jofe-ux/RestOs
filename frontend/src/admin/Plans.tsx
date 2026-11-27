import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { apiSend } from '../api/client'
import { PageHeader, StatusChip } from '../components/ui'
import { LIMIT_KEYS, url, type ModuleInfo, type Plan, type PlanModule } from './api'
import { useAction, useCan, usePlatform } from './hooks'
import { Card, input, Labeled, Loaded, plain, primary, row } from './ui'

export function Plans() {
  const { t } = useTranslation()
  const can = useCan()
  const plans = usePlatform<Plan[]>('plans/')
  const modules = usePlatform<ModuleInfo[]>('modules/')
  const [editing, setEditing] = useState<Plan | 'new' | null>(null)
  const manage = can('platform.plan.manage')
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('nav.items.plans')} />
      <Card title={t('admin.plans.list')}>
        <Loaded query={plans}>
          {(list) => (
            <ul className="flex flex-col divide-y divide-outline-variant/40">
              {list.length === 0 && <li className="py-space-sm">{t('admin.empty')}</li>}
              {list.map((p) => (
                <li key={p.id} aria-label={p.name} className={row}>
                  <span className="min-w-[10rem] flex-1 text-headline-sm">{p.name}</span>
                  <span className="text-body-sm text-on-surface-variant">
                    {t('admin.plans.summary', { modules: p.modules.filter((m) => m.included).length, days: p.trial_days })}
                  </span>
                  <span className="text-body-sm tabular-nums">
                    {p.prices.length ? p.prices.slice(-1).map((x) => `${x.currency} ${x.amount} / ${t(`admin.cycle.${x.billing_cycle}`)}`) : t('admin.plans.noPrice')}
                  </span>
                  <StatusChip tone={p.is_active ? 'ok' : 'mute'}>{t(p.is_active ? 'admin.plans.active' : 'admin.plans.inactive')}</StatusChip>
                  {manage && <button type="button" className={plain} onClick={() => setEditing(p)}>{t('admin.plans.edit')}</button>}
                </li>
              ))}
            </ul>
          )}
        </Loaded>
        {manage && <button type="button" className={`${primary} self-start`} onClick={() => setEditing('new')}>{t('admin.plans.new')}</button>}
      </Card>
      {editing && modules.data && (
        <PlanForm
          key={editing === 'new' ? 'new' : editing.id}
          plan={editing === 'new' ? null : editing}
          catalog={modules.data}
          onClose={() => setEditing(null)}
        />
      )}
    </div>
  )
}

function PlanForm({ plan, catalog, onClose }: { plan: Plan | null; catalog: ModuleInfo[]; onClose: () => void }) {
  const { t } = useTranslation()
  const { run, busy, notice } = useAction()
  const [saved, setSaved] = useState<Plan | null>(plan)
  const [name, setName] = useState(plan?.name ?? '')
  const [trial, setTrial] = useState(String(plan?.trial_days ?? 0))
  const [active, setActive] = useState(plan?.is_active ?? true)
  const [modules, setModules] = useState<PlanModule[]>(plan?.modules ?? [])
  const [limits, setLimits] = useState<Record<string, string>>(
    Object.fromEntries(Object.entries(plan?.limits ?? {}).map(([k, v]) => [k, v === null ? '' : String(v)])),
  )
  const [price, setPrice] = useState(() => ({ amount: '', currency: 'BOB', billing_cycle: 'monthly', valid_from: new Date().toLocaleDateString('en-CA') }))
  const included = new Set(modules.filter((m) => m.included).map((m) => m.module))

  /** Marcar un módulo incluye sus dependencias; desmarcarlo retira los que dependen de él. */
  function toggle(code: string) {
    const next = new Set(included)
    if (next.has(code)) {
      const drop = (c: string) => {
        next.delete(c)
        catalog.filter((m) => m.depends_on.includes(c) && next.has(m.code)).forEach((m) => drop(m.code))
      }
      drop(code)
    } else {
      const add = (c: string) => {
        const info = catalog.find((m) => m.code === c)
        if (!info || info.is_core || next.has(c)) return
        next.add(c)
        info.depends_on.forEach(add)
      }
      add(code)
    }
    const addons = modules.filter((m) => !m.included && !next.has(m.module))
    setModules([...[...next].map((module) => ({ module, included: true, addon_price: null })), ...addons])
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    const body = {
      name,
      is_active: active,
      trial_days: Number(trial),
      sort: plan?.sort ?? 0,
      modules,
      limits: Object.fromEntries(Object.entries(limits).filter(([, v]) => v !== '').map(([k, v]) => [k, Number(v)])),
    }
    void run(async () => {
      setSaved(await apiSend<Plan>(saved ? 'PUT' : 'POST', url(saved ? `plans/${saved.id}/` : 'plans/'), body))
    }, t('admin.saved'))
  }

  const title = saved ? t('admin.plans.editing', { name: saved.name }) : t('admin.plans.new')
  return (
    <Card title={title}>
      {notice}
      <form aria-label={t('admin.plans.form')} onSubmit={submit} className="flex flex-col gap-space-lg">
        <div className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3">
          <Labeled label={t('admin.plans.name')}>
            <input className={input} required value={name} onChange={(e) => setName(e.target.value)} />
          </Labeled>
          <Labeled label={t('admin.plans.trial')}>
            <input className={input} type="number" min={0} max={365} required value={trial} onChange={(e) => setTrial(e.target.value)} />
          </Labeled>
          <label className="flex min-h-[44px] items-center gap-space-sm">
            <input type="checkbox" className="h-5 w-5 accent-primary" checked={active} onChange={(e) => setActive(e.target.checked)} />
            {t('admin.plans.available')}
          </label>
        </div>
        <fieldset className="grid grid-cols-1 gap-x-space-xl sm:grid-cols-2">
          <legend className="text-headline-sm">{t('admin.tenants.modules')}</legend>
          {catalog.filter((m) => !m.is_core).map((m) => (
            <label key={m.code} className="flex min-h-[44px] items-center gap-space-sm">
              <input type="checkbox" className="h-5 w-5 accent-primary" checked={included.has(m.code)} onChange={() => toggle(m.code)} />
              {m.name}
            </label>
          ))}
        </fieldset>
        <fieldset className="grid grid-cols-1 gap-gutter sm:grid-cols-3">
          <legend className="text-headline-sm">{t('admin.plans.limits')}</legend>
          {LIMIT_KEYS.map((key) => (
            <Labeled key={key} label={t(`admin.limits.${key}`)}>
              <input className={input} type="number" min={0} value={limits[key] ?? ''} onChange={(e) => setLimits({ ...limits, [key]: e.target.value })} />
            </Labeled>
          ))}
        </fieldset>
        <p className="text-body-sm text-on-surface-variant">{t('admin.plans.hint')}</p>
        <div className={row}>
          <button type="submit" className={primary} disabled={busy}>{t('admin.plans.save')}</button>
          <button type="button" className={plain} onClick={onClose}>{t('admin.plans.close')}</button>
        </div>
      </form>
      {saved && (
        <form
          aria-label={t('admin.plans.price')}
          onSubmit={(e) => {
            e.preventDefault()
            void run(() => apiSend('POST', url(`plans/${saved.id}/prices/`), price), t('admin.plans.priceSaved'))
          }}
          className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-5"
        >
          <h3 className="text-headline-sm sm:col-span-5">{t('admin.plans.price')}</h3>
          <Labeled label={t('admin.plans.amount')}>
            <input className={input} type="number" min="0" step="0.01" required value={price.amount} onChange={(e) => setPrice({ ...price, amount: e.target.value })} />
          </Labeled>
          <Labeled label={t('admin.plans.currency')}>
            <input className={input} required pattern="[A-Z]{3}" maxLength={3} value={price.currency} onChange={(e) => setPrice({ ...price, currency: e.target.value.toUpperCase() })} />
          </Labeled>
          <Labeled label={t('admin.plans.cycle')}>
            <select className={input} value={price.billing_cycle} onChange={(e) => setPrice({ ...price, billing_cycle: e.target.value })}>
              <option value="monthly">{t('admin.cycle.monthly')}</option>
              <option value="annual">{t('admin.cycle.annual')}</option>
            </select>
          </Labeled>
          <Labeled label={t('admin.plans.from')}>
            <input className={input} type="date" required value={price.valid_from} onChange={(e) => setPrice({ ...price, valid_from: e.target.value })} />
          </Labeled>
          <button type="submit" className={primary} disabled={busy}>{t('admin.plans.addPrice')}</button>
        </form>
      )}
    </Card>
  )
}
