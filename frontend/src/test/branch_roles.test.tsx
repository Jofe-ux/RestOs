import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import { setActiveBranch } from '../api/client'
import { forgetBranches } from '../auth/branch'
import es from '../i18n/es.json'

const CURRENT = { membership_id: 'm1', tenant_id: 't1', name: 'La Terraza' }
const BRANCHES = [{ id: 'b1', name: 'Central' }, { id: 'b2', name: 'Sur' }]
const ROLES = [
  { id: 'r-pro', name: 'Propietario', base_code: 'PRO', is_locked: true, is_system: true, permissions: ['core.role.view'] },
  { id: 'r-x', name: 'Revisor', base_code: '', is_locked: false, is_system: false, permissions: ['core.user.view', 'pos.payment.create'] },
]
const CATALOG = [
  { code: 'core.user.view', module: 'core', grantable: true },
  { code: 'core.audit.view', module: 'core', grantable: true },
  { code: 'core.role.manage', module: 'core', grantable: false },
  { code: 'pos.payment.create', module: 'pos', grantable: false },
]

function fakeServer(options: { forbiddenBranch?: string; saveError?: string } = {}) {
  const calls: { url: string; method: string; branch: string | undefined; body: unknown }[] = []
  const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET'
      const branch = (init.headers as Record<string, string> | undefined)?.['X-Branch-Id']
      calls.push({ url, method, branch, body: typeof init.body === 'string' ? JSON.parse(init.body) : null })
      const reply = (r: Response) => Promise.resolve(r)
      if (url.endsWith('/auth/csrf/')) return reply(json(null, 204))
      if (url.endsWith('/auth/session/')) return reply(json({ authenticated: true, via: 'password', memberships: [CURRENT], current: CURRENT }))
      if (url.endsWith('/api/v1/me/')) {
        if (branch && branch === options.forbiddenBranch) return reply(json({ detail: 'no' }, 403))
        const admin = ['core.user.view', 'core.user.manage_roles', 'core.role.view', 'core.role.manage']
        return reply(
          json({
            membership_id: 'm1', roles: ['PRO'], modules: ['core'], subscription_status: 'active', branches: BRANCHES,
            permissions: branch === 'b2' ? ['core.notification.view'] : [...admin, 'core.notification.view'],
          }),
        )
      }
      if (method !== 'GET') return reply(options.saveError ? json({ message: options.saveError }, 403) : json({}, 200))
      if (url.endsWith('/roles/') && url.includes('/employees/')) return reply(json({ assignments: [{ branch_id: 'b1', role_id: 'r-x' }] }))
      if (url.endsWith('/api/v1/roles/')) return reply(json(ROLES))
      if (url.endsWith('/permissions/')) return reply(json(CATALOG))
      if (url.endsWith('/employees/')) {
        return reply(
          json({
            employees: [{ id: 'm2', display_name: 'Luis', status: 'active', roles: ['Revisor'], has_pin: false, pin_blocked: false, manageable: true }],
            assignable_roles: [], invitable_roles: [],
          }),
        )
      }
      return reply(json({ status: 'ready', database: 'ok', redis: 'ok' }))
    }),
  )
  return { calls, sent: (suffix: string, method = 'GET') => calls.filter((c) => c.url.endsWith(suffix) && c.method === method) }
}

function renderAt(path: string) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
  forgetBranches()
  setActiveBranch(null)
})

describe('selector de sucursal', () => {
  it('elige la primera, la envía al servidor y al cambiar ajusta el menú', async () => {
    const server = fakeServer()
    const user = renderAt('/app/notifications')
    const selector = await screen.findByRole('combobox', { name: es.shell.branch })
    await waitFor(() => expect(server.sent('/api/v1/me/').at(-1)!.branch).toBe('b1'))
    const nav = screen.getByRole('navigation', { name: es.shell.restaurantSubtitle })
    expect(await within(nav).findByText(es.nav.items.users)).toBeInTheDocument()
    await user.selectOptions(selector, 'b2')
    await waitFor(() => expect(within(nav).queryByText(es.nav.items.users)).toBeNull())
    expect(server.sent('/api/v1/me/').at(-1)!.branch).toBe('b2')
    expect(localStorage.getItem('restoos.branch.m1')).toBe('b2')
    expect(server.sent('/auth/session/').every((c) => !c.branch)).toBe(true) // el acceso no lleva sucursal
  })

  it('descarta una sucursal recordada que ya no corresponde', async () => {
    localStorage.setItem('restoos.branch.m1', 'b-ajena')
    const server = fakeServer({ forbiddenBranch: 'b-ajena' })
    renderAt('/app/notifications')
    await screen.findByRole('combobox', { name: es.shell.branch })
    await waitFor(() => expect(server.sent('/api/v1/me/').at(-1)!.branch).toBe('b1'))
  })
})

describe('edición de roles', () => {
  it('no ofrece agregar permisos ajenos, pero deja quitar los que el rol ya tiene', async () => {
    const server = fakeServer()
    const user = renderAt('/app/users')
    const card = await screen.findByRole('region', { name: es.roles.title })
    const owner = await within(card).findByRole('listitem', { name: 'Propietario' })
    expect(within(owner).queryByRole('button')).toBeNull()
    await user.click(within(within(card).getByRole('listitem', { name: 'Revisor' })).getByRole('button', { name: es.admin.plans.edit }))
    const form = await within(card).findByRole('form', { name: es.roles.form })
    const box = (code: string) => within(form).getByRole('checkbox', { name: code, hidden: true })
    expect(box('core.role.manage')).toBeDisabled()
    expect(box('pos.payment.create')).toBeEnabled()
    await user.click(within(form).getByText(`${es.roles.modules.pos} (1)`))
    await user.click(box('pos.payment.create'))
    await user.click(within(form).getByRole('button', { name: es.users.save }))
    await waitFor(() => expect(server.sent('/roles/r-x/', 'PUT')[0].body).toEqual({ name: 'Revisor', permissions: ['core.user.view'] }))
  })

  it('asigna roles por sucursal y muestra el rechazo del servidor', async () => {
    const server = fakeServer({ saveError: 'Solo un propietario puede cambiar a un propietario.' })
    const user = renderAt('/app/users')
    const person = await screen.findByRole('listitem', { name: 'Luis' })
    await user.click(within(person).getByRole('button', { name: es.roles.assignButton }))
    const form = await within(person).findByRole('form', { name: es.roles.assign })
    const south = within(form).getByRole('group', { name: 'Sur' })
    await user.click(within(south).getByRole('checkbox', { name: 'Revisor' }))
    await user.click(within(form).getByRole('button', { name: es.users.save }))
    expect(await within(form).findByRole('alert')).toHaveTextContent('Solo un propietario')
    expect(server.sent('/employees/m2/roles/', 'PUT')[0].body).toEqual({
      assignments: [{ branch_id: 'b1', role_id: 'r-x' }, { branch_id: 'b2', role_id: 'r-x' }],
    })
  })
})
