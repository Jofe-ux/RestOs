import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { ApiError, apiGet, apiPost, apiSend } from '../api/client'
import { useMe, type Me } from '../auth/me'
import { PageHeader, StatusChip } from '../components/ui'
import { Assignments, Roles } from './Roles'

interface Employee {
  id: string
  display_name: string
  status: 'active' | 'suspended' | 'invited' | 'ended'
  roles: string[]
  has_pin: boolean
  pin_blocked: boolean
  manageable: boolean
}

interface Device {
  id: string
  name: string
  branch_name: string
  revoked_at: string | null
}

const input = 'h-11 w-full rounded-lg bg-surface-container-low px-space-md text-body-lg lg:text-body-md focus:outline-none focus:ring-2 focus:ring-primary-container'
const primary = 'h-11 rounded-lg bg-primary px-space-lg text-label-lg text-on-primary disabled:opacity-60'
const plain = 'min-h-[44px] rounded-lg px-space-md text-label-lg text-primary hover:bg-surface-container-low'

/** Clave del mensaje para un fallo. */
function problem(error: unknown, fallback: string): string {
  return error instanceof ApiError && error.status === 403 ? 'users.forbidden' : fallback
}

function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-label={title} className="flex flex-col gap-space-md rounded-xl bg-surface-container-lowest p-space-lg shadow-sm">
      <h2 className="text-headline-md">{title}</h2>
      {children}
    </section>
  )
}

function Labeled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-space-xs text-label-md text-on-surface-variant">
      {label}
      {children}
    </label>
  )
}

export function Users() {
  const { t } = useTranslation()
  const me = useMe().data
  if (!me) return <p role="status">{t('auth.session.checking')}</p>
  if (!me.permissions.includes('core.user.view')) return <p role="alert">{t('users.forbidden')}</p>
  return (
    <div className="flex flex-col gap-space-xl">
      <PageHeader title={t('users.title')} />
      <Staff me={me} />
      {me.permissions.includes('core.role.view') && <Roles me={me} />}
      {me.permissions.includes('core.device.view') && <Devices me={me} />}
    </div>
  )
}

function Staff({ me }: { me: Me }) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const key = ['employees', me.membership_id]
  const list = useQuery({
    queryKey: key,
    queryFn: () => apiGet<{ employees: Employee[]; assignable_roles: string[]; invitable_roles: string[] }>('/api/v1/employees/'),
  })
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [assigning, setAssigning] = useState<string | null>(null)
  const [pin, setPin] = useState('')
  const [form, setForm] = useState({ full_name: '', role: '', branch_id: '', pin: '' })
  const [busy, setBusy] = useState(false)
  const canCreate = me.permissions.includes('core.user.create')
  const roles = list.data?.assignable_roles ?? []
  const invitable = list.data?.invitable_roles ?? []
  const role = form.role || roles[0] || ''
  const branch = form.branch_id || me.branches[0]?.id || ''

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ ok: true, text: done })
      await client.invalidateQueries({ queryKey: key })
      return true
    } catch (error) {
      setMessage({ ok: false, text: t(problem(error, 'auth.errors.generic')) })
      return false
    } finally {
      setBusy(false)
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault()
    const body = { ...form, role, branch_id: branch }
    if (await run(() => apiPost('/api/v1/employees/', body), t('users.created'))) {
      setForm({ full_name: '', role: '', branch_id: '', pin: '' })
    }
  }

  async function savePin(event: FormEvent, id: string) {
    event.preventDefault()
    if (await run(() => apiSend('PUT', `/api/v1/employees/${id}/pin/`, { pin }), t('users.saved'))) {
      setEditing(null)
      setPin('')
    }
  }

  return (
    <Card title={t('users.staff')}>
      {message && (
        <p role={message.ok ? 'status' : 'alert'} className={message.ok ? 'text-primary' : 'text-error'}>
          {message.text}
        </p>
      )}
      {list.isError && <p role="alert">{t('users.loadError')}</p>}
      <ul className="flex flex-col divide-y divide-outline-variant/40">
        {list.data?.employees.map((e) => (
          <li key={e.id} aria-label={e.display_name} className="flex flex-wrap items-center gap-space-sm py-space-sm">
            <span className="min-w-[10rem] flex-1 break-words text-headline-sm">{e.display_name}</span>
            <span className="text-body-sm text-on-surface-variant">{e.roles.map((r) => t(`users.roles.${r}`, r)).join(', ')}</span>
            <StatusChip tone={e.status === 'active' ? 'ok' : 'mute'}>{t(`users.${e.status}`)}</StatusChip>
            <StatusChip tone={e.pin_blocked ? 'bad' : e.has_pin ? 'info' : 'mute'}>
              {t(e.pin_blocked ? 'users.blocked' : e.has_pin ? 'users.withPin' : 'users.noPin')}
            </StatusChip>
            {canCreate && e.status === 'invited' && e.roles.every((r) => invitable.includes(r)) && (
              <button
                type="button"
                className={plain}
                disabled={busy}
                onClick={() => void run(() => apiPost(`/api/v1/employees/${e.id}/invitation/`), t('users.resent'))}
              >
                {t('users.resend')}
              </button>
            )}
            {canCreate && e.manageable && e.status !== 'invited' && e.id !== me.membership_id && (
              <>
                <button type="button" className={plain} onClick={() => { setEditing(e.id); setPin('') }}>
                  {t('users.resetPin')}
                </button>
                <button
                  type="button"
                  className={plain}
                  disabled={busy}
                  onClick={() => void run(() => apiSend('PUT', `/api/v1/employees/${e.id}/status/`, { active: e.status !== 'active' }), '')}
                >
                  {t(e.status === 'active' ? 'users.deactivate' : 'users.activate')}
                </button>
              </>
            )}
            {me.permissions.includes('core.user.manage_roles') && (
              <button type="button" className={plain} onClick={() => setAssigning(assigning === e.id ? null : e.id)}>
                {t('roles.assignButton')}
              </button>
            )}
            {assigning === e.id && <Assignments me={me} employeeId={e.id} onClose={() => setAssigning(null)} />}
            {editing === e.id && (
              <form onSubmit={(event) => void savePin(event, e.id)} className="flex w-full flex-wrap items-end gap-space-sm">
                <Labeled label={t('users.newPin')}>
                  <input className={input} type="password" inputMode="numeric" autoComplete="off" maxLength={6} required value={pin} onChange={(ev) => setPin(ev.target.value)} />
                </Labeled>
                <button type="submit" className={primary} disabled={busy}>{t('users.save')}</button>
                <button type="button" className={plain} onClick={() => setEditing(null)}>{t('users.cancel')}</button>
              </form>
            )}
          </li>
        ))}
      </ul>
      {canCreate && roles.length > 0 && (
        <form onSubmit={(e) => void create(e)} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-2 xl:grid-cols-5">
          <Labeled label={t('users.name')}>
            <input className={input} required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </Labeled>
          <Labeled label={t('users.role')}>
            <select className={input} value={role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {roles.map((r) => <option key={r} value={r}>{t(`users.roles.${r}`)}</option>)}
            </select>
          </Labeled>
          <Labeled label={t('users.branch')}>
            <select className={input} value={branch} onChange={(e) => setForm({ ...form, branch_id: e.target.value })}>
              {me.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </Labeled>
          <Labeled label={t('users.pin')}>
            <input className={input} type="password" inputMode="numeric" autoComplete="off" maxLength={6} required value={form.pin} onChange={(e) => setForm({ ...form, pin: e.target.value })} />
          </Labeled>
          <button type="submit" className={primary} disabled={busy}>{t('users.create')}</button>
        </form>
      )}
      {canCreate && invitable.length > 0 && <Invite roles={invitable} me={me} run={run} busy={busy} />}
    </Card>
  )
}

function Invite({ roles, me, run, busy }: {
  roles: string[]
  me: Me
  run: (action: () => Promise<unknown>, done: string) => Promise<boolean>
  busy: boolean
}) {
  const { t } = useTranslation()
  const [form, setForm] = useState({ full_name: '', email: '', role: '', branch_id: '' })
  const role = form.role || (roles.includes('ADM') ? 'ADM' : roles[0])
  const branch = form.branch_id || me.branches[0]?.id || ''

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = { ...form, role, branch_id: branch }
    if (await run(() => apiPost('/api/v1/employees/invitations/', body), t('users.invitationSent'))) {
      setForm({ full_name: '', email: '', role: '', branch_id: '' })
    }
  }

  return (
    <form aria-label={t('users.invite')} onSubmit={(e) => void submit(e)} className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-2 xl:grid-cols-5">
      <h3 className="text-headline-sm sm:col-span-2 xl:col-span-5">{t('users.invite')}</h3>
      <Labeled label={t('users.name')}>
        <input className={input} required value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
      </Labeled>
      <Labeled label={t('auth.email')}>
        <input className={input} type="email" required value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
      </Labeled>
      <Labeled label={t('users.role')}>
        <select className={input} value={role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
          {roles.map((r) => <option key={r} value={r}>{t(`users.roles.${r}`)}</option>)}
        </select>
      </Labeled>
      <Labeled label={t('users.branch')}>
        <select className={input} value={branch} onChange={(e) => setForm({ ...form, branch_id: e.target.value })}>
          {me.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
        </select>
      </Labeled>
      <button type="submit" className={primary} disabled={busy}>{t('users.sendInvitation')}</button>
    </form>
  )
}

function Devices({ me }: { me: Me }) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const key = ['devices', me.membership_id]
  const list = useQuery({ queryKey: key, queryFn: () => apiGet<Device[]>('/api/v1/devices/') })
  const [name, setName] = useState('')
  const [branchId, setBranchId] = useState('')
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const manage = me.permissions.includes('core.device.manage')
  const branch = branchId || me.branches[0]?.id || ''

  async function run(action: () => Promise<unknown>, done: string) {
    setMessage(null)
    try {
      await action()
      setMessage({ ok: true, text: done })
      await client.invalidateQueries({ queryKey: key })
    } catch (error) {
      setMessage({ ok: false, text: t(problem(error, 'auth.errors.generic')) })
    }
  }

  return (
    <Card title={t('users.devices')}>
      {message?.text && (
        <p role={message.ok ? 'status' : 'alert'} className={message.ok ? 'text-primary' : 'text-error'}>
          {message.text} {message.ok && <Link to="/terminal" className="underline">{t('users.openTerminal')}</Link>}
        </p>
      )}
      {list.data?.length === 0 && <p className="text-body-md text-on-surface-variant">{t('users.noDevices')}</p>}
      <ul className="flex flex-col divide-y divide-outline-variant/40">
        {list.data?.map((d) => (
          <li key={d.id} aria-label={d.name} className="flex flex-wrap items-center gap-space-sm py-space-sm">
            <span className="min-w-[10rem] flex-1 break-words text-headline-sm">{d.name}</span>
            <span className="text-body-sm text-on-surface-variant">{d.branch_name}</span>
            {d.revoked_at ? (
              <StatusChip tone="mute">{t('users.revoked')}</StatusChip>
            ) : (
              manage && (
                <button type="button" className={plain} onClick={() => void run(() => apiPost(`/api/v1/devices/${d.id}/revoke/`), '')}>
                  {t('users.revoke')}
                </button>
              )
            )}
          </li>
        ))}
      </ul>
      {manage && (
        <form
          onSubmit={(e) => {
            e.preventDefault()
            void run(() => apiPost('/api/v1/devices/', { name, branch_id: branch }), t('users.linked')).then(() => setName(''))
          }}
          className="grid grid-cols-1 items-end gap-gutter sm:grid-cols-3"
        >
          <Labeled label={t('users.deviceName')}>
            <input className={input} required value={name} onChange={(e) => setName(e.target.value)} />
          </Labeled>
          <Labeled label={t('users.branch')}>
            <select className={input} value={branch} onChange={(e) => setBranchId(e.target.value)}>
              {me.branches.map((b) => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </Labeled>
          <button type="submit" className={primary}>{t('users.link')}</button>
        </form>
      )}
    </Card>
  )
}
