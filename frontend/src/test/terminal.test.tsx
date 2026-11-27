import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import es from '../i18n/es.json'

const MEMBER = { membership_id: 'm-ana', name: 'Ana Flores' }
const CURRENT = { membership_id: 'm1', tenant_id: 't1', name: 'La Terraza' }

interface Options {
  unlinked?: boolean
  loginError?: { status: number; code: string; retry_after?: number }
  signedIn?: boolean
  permissions?: string[]
}

function fakeServer(options: Options = {}) {
  let session: 'none' | 'pin' | 'password' = options.signedIn ? 'password' : 'none'
  const calls: { url: string; method: string; body: Record<string, unknown> | null }[] = []
  const employees = [
    { id: 'm1', display_name: 'Dueña', status: 'active', roles: ['PRO'], has_pin: false, pin_blocked: false, manageable: false },
    { id: 'm2', display_name: 'Luis', status: 'active', roles: ['MES'], has_pin: true, pin_blocked: true, manageable: true },
  ]
  const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET'
      calls.push({ url, method, body: typeof init.body === 'string' ? JSON.parse(init.body) : null })
      if (url.endsWith('/auth/csrf/')) return Promise.resolve(json(null, 204))
      if (url.endsWith('/auth/session/')) {
        const in_ = session !== 'none'
        return Promise.resolve(
          json({ authenticated: in_, via: in_ ? session : null, memberships: in_ ? [CURRENT] : [], current: in_ ? CURRENT : null }),
        )
      }
      if (url.endsWith('/auth/logout/')) {
        session = 'none'
        return Promise.resolve(json(null, 204))
      }
      if (url.endsWith('/terminal/login/')) {
        if (options.loginError) return Promise.resolve(json(options.loginError, options.loginError.status))
        session = 'pin'
        return Promise.resolve(json(null, 204))
      }
      if (url.endsWith('/terminal/')) {
        return Promise.resolve(
          options.unlinked
            ? json({ code: 'terminal_unknown' }, 403)
            : json({ name: 'Caja 1', branch_name: 'Central', members: [MEMBER] }),
        )
      }
      if (url.endsWith('/api/v1/me/')) {
        return Promise.resolve(
          json({
            membership_id: 'm1', permissions: options.permissions ?? ['core.notification.view'], modules: ['core'],
            roles: [], subscription_status: 'active', branches: [{ id: 'b1', name: 'Central' }],
          }),
        )
      }
      if (url.endsWith('/employees/') && method === 'GET') return Promise.resolve(json({ employees, assignable_roles: ['MES', 'CAJ'] }))
      if (url.endsWith('/devices/') && method === 'GET') return Promise.resolve(json([]))
      if (method !== 'GET') return Promise.resolve(json({}, 201))
      return Promise.resolve(json({ status: 'ready', database: 'ok', redis: 'ok' }))
    }),
  )
  return { calls, sent: (suffix: string, method = 'POST') => calls.filter((c) => c.url.endsWith(suffix) && c.method === method) }
}

function Where() {
  return <output data-testid="where">{useLocation().pathname}</output>
}

function renderAt(path: string) {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={[path]}>
        <App />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return userEvent.setup()
}

const where = () => screen.getByTestId('where').textContent
afterEach(() => vi.restoreAllMocks())

async function typePin(user: ReturnType<typeof userEvent.setup>, pin: string) {
  for (const digit of pin) await user.click(screen.getByRole('button', { name: digit }))
}

describe('pantalla de PIN', () => {
  it('elige a la persona, confirma un PIN de 4 dígitos y entra; al salir vuelve a la terminal', async () => {
    const server = fakeServer()
    const user = renderAt('/terminal')
    await user.click(await screen.findByRole('button', { name: MEMBER.name }))
    const submit = screen.getByRole('button', { name: es.pin.submit })
    await typePin(user, '258')
    expect(submit).toBeDisabled()
    await typePin(user, '0')
    await user.click(submit)
    await waitFor(() => expect(where()).toBe('/app/notifications'))
    expect(server.sent('/terminal/login/')[0].body).toEqual({ membership_id: MEMBER.membership_id, pin: '2580' })
    await user.click(await screen.findByRole('button', { name: es.auth.logout }))
    await waitFor(() => expect(where()).toBe('/terminal'))
  })

  it('con 6 dígitos se envía solo', async () => {
    const server = fakeServer()
    const user = renderAt('/terminal')
    await user.click(await screen.findByRole('button', { name: MEMBER.name }))
    await typePin(user, '258013')
    await waitFor(() => expect(server.sent('/terminal/login/')).toHaveLength(1))
  })

  it.each([
    [{ status: 401, code: 'invalid_pin' }, es.terminal.errors.invalid_pin],
    [{ status: 423, code: 'pin_locked', retry_after: 300 }, es.terminal.errors.pin_locked.replace('{{minutes}}', '5')],
    [{ status: 423, code: 'pin_blocked' }, es.terminal.errors.pin_blocked],
    [{ status: 500, code: '' }, es.auth.errors.generic],
  ])('explica el fallo %o', async (loginError, message) => {
    fakeServer({ loginError })
    const user = renderAt('/terminal')
    await user.click(await screen.findByRole('button', { name: MEMBER.name }))
    await typePin(user, '999911')
    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(where()).toBe('/terminal')
  })

  it('un equipo sin vincular lo explica', async () => {
    fakeServer({ unlinked: true })
    renderAt('/terminal')
    expect(await screen.findByRole('heading', { name: es.terminal.unknownTitle })).toBeInTheDocument()
  })
})

describe('usuarios y terminales', () => {
  const ADMIN = ['core.user.view', 'core.user.create', 'core.device.view', 'core.device.manage']

  it('crea un usuario con rol, sucursal y PIN', async () => {
    const server = fakeServer({ signedIn: true, permissions: ADMIN })
    const user = renderAt('/app/users')
    const staff = await screen.findByRole('region', { name: es.users.staff })
    await user.type(await within(staff).findByLabelText(es.users.name), 'Marta Rojas')
    await user.type(within(staff).getByLabelText(es.users.pin), '2580')
    await user.click(within(staff).getByRole('button', { name: es.users.create }))
    expect(await within(staff).findByText(es.users.created)).toBeInTheDocument()
    expect(server.sent('/employees/')[0].body).toEqual({ full_name: 'Marta Rojas', role: 'MES', branch_id: 'b1', pin: '2580' })
  })

  it('solo ofrece gestionar a quien se puede, y restablece el PIN', async () => {
    const server = fakeServer({ signedIn: true, permissions: ADMIN })
    const user = renderAt('/app/users')
    const owner = await screen.findByRole('listitem', { name: 'Dueña' })
    expect(within(owner).queryByRole('button')).toBeNull()
    const luis = screen.getByRole('listitem', { name: 'Luis' })
    expect(within(luis).getByText(es.users.blocked)).toBeInTheDocument()
    await user.click(within(luis).getByRole('button', { name: es.users.resetPin }))
    await user.type(within(luis).getByLabelText(es.users.newPin), '9753')
    await user.click(within(luis).getByRole('button', { name: es.users.save }))
    await waitFor(() => expect(server.sent('/employees/m2/pin/', 'PUT')[0].body).toEqual({ pin: '9753' }))
  })

  it('vincula este navegador como terminal', async () => {
    const server = fakeServer({ signedIn: true, permissions: ADMIN })
    const user = renderAt('/app/users')
    const devices = await screen.findByRole('region', { name: es.users.devices })
    await user.type(within(devices).getByLabelText(es.users.deviceName), 'Caja 1')
    await user.click(within(devices).getByRole('button', { name: es.users.link }))
    expect(await within(devices).findByRole('link', { name: es.users.openTerminal })).toBeInTheDocument()
    expect(server.sent('/devices/')[0].body).toEqual({ name: 'Caja 1', branch_id: 'b1' })
  })

  it('sin permiso no muestra nada del personal', async () => {
    const server = fakeServer({ signedIn: true, permissions: ['core.notification.view'] })
    renderAt('/app/users')
    expect(await screen.findByRole('alert')).toHaveTextContent(es.users.forbidden)
    expect(server.sent('/employees/', 'GET')).toHaveLength(0)
  })
})
