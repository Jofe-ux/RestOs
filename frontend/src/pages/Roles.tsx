import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { ApiError, apiGet, apiSend } from '../api/client'
import { Card, input, Labeled, plain, primary, row } from '../admin/ui'
import type { Me } from '../auth/me'
import { useActiveBranch } from '../auth/branch'

export interface Role {
  id: string
  name: string
  base_code: string
  is_locked: boolean
  is_system: boolean
  permissions: string[]
}

interface Permission {
  code: string
  module: string
  grantable: boolean
}

function useRoles(me: Me) {
  return useQuery({
    queryKey: ['roles', me.membership_id],
    queryFn: () => apiGet<Role[]>('/api/v1/roles/'),
    enabled: me.permissions.includes('core.role.view'),
  })
}

function useSave(me: Me) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  async function save(action: () => Promise<unknown>) {
    setBusy(true)
    setMessage(null)
    try {
      await action()
      setMessage({ ok: true, text: t('admin.saved') })
      await Promise.all(
        ['roles', 'employees', 'assignments', 'me'].map((k) => client.invalidateQueries({ queryKey: [k] })),
      )
      return true
    } catch (error) {
      const api = error instanceof ApiError ? error : null
      setMessage({ ok: false, text: api?.detail || t(api?.status === 403 ? 'users.forbidden' : 'auth.errors.generic') })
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
  return { save, busy, notice, key: me.membership_id }
}

/** Roles del restaurante y sus permisos. El servidor impide otorgar lo que uno no tiene. */
export function Roles({ me }: { me: Me }) {
  const { t } = useTranslation()
  const roles = useRoles(me)
  const branch = useActiveBranch(me.membership_id)
  const catalog = useQuery({
    queryKey: ['permissions', me.membership_id, branch],
    queryFn: () => apiGet<Permission[]>('/api/v1/permissions/'),
  })
  const [editing, setEditing] = useState<Role | 'new' | null>(null)
  const manage = me.permissions.includes('core.role.manage')

  return (
    <Card title={t('roles.title')}>
      {(roles.isError || catalog.isError) && <p role="alert">{t('users.loadError')}</p>}
      <ul className="flex flex-col divide-y divide-outline-variant/40">
        {roles.data?.map((r) => (
          <li key={r.id} aria-label={r.name} className={row}>
            <span className="min-w-[10rem] flex-1 text-headline-sm">{r.name}</span>
            <span className="text-body-sm text-on-surface-variant">{t('roles.count', { count: r.permissions.length })}</span>
            {r.is_locked ? (
              <span className="text-body-sm text-on-surface-variant">{t('roles.locked')}</span>
            ) : (
              manage && <button type="button" className={plain} onClick={() => setEditing(r)}>{t('admin.plans.edit')}</button>
            )}
          </li>
        ))}
      </ul>
      {manage && <button type="button" className={`${primary} self-start`} onClick={() => setEditing('new')}>{t('roles.new')}</button>}
      {editing && catalog.data && (
        <RoleForm
          key={editing === 'new' ? 'new' : editing.id}
          me={me}
          role={editing === 'new' ? null : editing}
          catalog={catalog.data}
          onClose={() => setEditing(null)}
        />
      )}
    </Card>
  )
}

function RoleForm({ me, role, catalog, onClose }: { me: Me; role: Role | null; catalog: Permission[]; onClose: () => void }) {
  const { t } = useTranslation()
  const { save, busy, notice } = useSave(me)
  const [name, setName] = useState(role?.name ?? '')
  const [selected, setSelected] = useState(() => new Set(role?.permissions ?? []))
  const original = new Set(role?.permissions ?? [])
  const modules = [...new Set(catalog.map((p) => p.module))]

  function toggle(code: string) {
    const next = new Set(selected)
    if (!next.delete(code)) next.add(code)
    setSelected(next)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const body = { name, permissions: [...selected] }
    const ok = await save(() => apiSend(role ? 'PUT' : 'POST', role ? `/api/v1/roles/${role.id}/` : '/api/v1/roles/', body))
    if (ok && !role) onClose()
  }

  return (
    <form aria-label={t('roles.form')} onSubmit={(e) => void submit(e)} className="flex flex-col gap-space-md rounded-lg bg-surface-container-low p-space-md">
      {notice}
      <Labeled label={t('roles.name')}>
        <input className={`${input} bg-surface-container-lowest`} required maxLength={80} disabled={role?.is_system} value={name} onChange={(e) => setName(e.target.value)} />
      </Labeled>
      <p className="text-body-sm text-on-surface-variant">{t('roles.hint')}</p>
      {modules.map((module) => (
        <details key={module} className="rounded-lg bg-surface-container-lowest px-space-md">
          <summary className="flex min-h-[44px] cursor-pointer items-center text-label-lg">
            {`${t(`roles.modules.${module}`, module)} (${catalog.filter((p) => p.module === module && selected.has(p.code)).length})`}
          </summary>
          <div className="grid grid-cols-1 gap-x-space-lg pb-space-sm sm:grid-cols-2">
            {catalog.filter((p) => p.module === module).map((p) => (
              <label key={p.code} className="flex min-h-[44px] items-center gap-space-sm break-all text-body-sm">
                <input
                  type="checkbox"
                  className="h-5 w-5 shrink-0 accent-primary"
                  checked={selected.has(p.code)}
                  disabled={!p.grantable && !original.has(p.code)}
                  onChange={() => toggle(p.code)}
                />
                {p.code}
              </label>
            ))}
          </div>
        </details>
      ))}
      <div className={row}>
        <button type="submit" className={primary} disabled={busy}>{t('users.save')}</button>
        <button type="button" className={plain} onClick={onClose}>{t('admin.plans.close')}</button>
      </div>
    </form>
  )
}

/** Qué roles tiene una persona en cada sucursal. */
export function Assignments({ me, employeeId, onClose }: { me: Me; employeeId: string; onClose: () => void }) {
  const { t } = useTranslation()
  const roles = useRoles(me)
  const current = useQuery({
    queryKey: ['assignments', employeeId],
    queryFn: () => apiGet<{ assignments: { branch_id: string; role_id: string }[] }>(`/api/v1/employees/${employeeId}/roles/`),
    staleTime: 0,
  })
  if (current.isError || roles.isError) return <p role="alert">{t('users.loadError')}</p>
  if (!current.data || !roles.data) return <p role="status">{t('admin.loading')}</p>
  return (
    <AssignmentForm
      me={me}
      employeeId={employeeId}
      roles={roles.data}
      initial={current.data.assignments.map((a) => `${a.branch_id}|${a.role_id}`)}
      onClose={onClose}
    />
  )
}

function AssignmentForm({ me, employeeId, roles, initial, onClose }: { me: Me; employeeId: string; roles: Role[]; initial: string[]; onClose: () => void }) {
  const { t } = useTranslation()
  const { save, busy, notice } = useSave(me)
  const [selected, setSelected] = useState(() => new Set(initial))

  function toggle(value: string) {
    const next = new Set(selected)
    if (!next.delete(value)) next.add(value)
    setSelected(next)
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    const assignments = [...selected].map((value) => {
      const [branch_id, role_id] = value.split('|')
      return { branch_id, role_id }
    })
    await save(() => apiSend('PUT', `/api/v1/employees/${employeeId}/roles/`, { assignments }))
  }

  return (
    <form aria-label={t('roles.assign')} onSubmit={(e) => void submit(e)} className="flex w-full flex-col gap-space-md rounded-lg bg-surface-container-low p-space-md">
      {notice}
      {me.branches.map((branch) => (
        <fieldset key={branch.id} className="grid grid-cols-2 gap-x-space-md sm:grid-cols-3">
          <legend className="text-label-lg">{branch.name}</legend>
          {roles.map((r) => (
            <label key={r.id} className="flex min-h-[44px] items-center gap-space-sm text-body-md">
              <input type="checkbox" className="h-5 w-5 shrink-0 accent-primary" checked={selected.has(`${branch.id}|${r.id}`)} onChange={() => toggle(`${branch.id}|${r.id}`)} />
              {r.name}
            </label>
          ))}
        </fieldset>
      ))}
      <div className={row}>
        <button type="submit" className={primary} disabled={busy}>{t('users.save')}</button>
        <button type="button" className={plain} onClick={onClose}>{t('admin.plans.close')}</button>
      </div>
    </form>
  )
}
