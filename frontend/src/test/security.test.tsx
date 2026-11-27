import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import es from '../i18n/es.json'

const CURRENT = { membership_id: 'm1', tenant_id: 't1', name: 'La Terraza' }
const PASSWORD = 'contrasena-de-prueba-1'

interface Options {
  signedIn?: boolean
  mfaRequired?: boolean
  needsCode?: boolean
  resetFails?: boolean
}

function fakeServer(options: Options = {}) {
  const state = { signedIn: options.signedIn ?? false, enabled: false }
  const calls: { url: string; body: Record<string, unknown> | null }[] = []
  const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init: RequestInit = {}) => {
      const body = typeof init.body === 'string' ? JSON.parse(init.body) : null
      calls.push({ url, body })
      const reply = (r: Response) => Promise.resolve(r)
      if (url.endsWith('/auth/csrf/')) return reply(json(null, 204))
      if (url.endsWith('/auth/session/')) {
        const in_ = state.signedIn
        return reply(json({ authenticated: in_, via: in_ ? 'password' : null, memberships: in_ ? [CURRENT] : [], current: in_ ? CURRENT : null }))
      }
      if (url.endsWith('/auth/login/')) {
        if (options.needsCode && !body.code) return reply(json({ code: 'mfa_required' }, 401))
        if (options.needsCode && body.code !== '123456') return reply(json({ code: 'mfa_invalid' }, 401))
        state.signedIn = true
        return reply(json({ memberships: [CURRENT] }))
      }
      if (url.endsWith('/auth/select/')) return reply(json({}))
      if (url.endsWith('/auth/logout/')) {
        state.signedIn = false
        return reply(json(null, 204))
      }
      if (url.endsWith('/auth/mfa/')) return reply(json({ enabled: state.enabled, recovery_left: state.enabled ? 10 : 0 }))
      if (url.endsWith('/mfa/setup/')) return reply(json({ secret: 'ABCDEFGHIJKLMNOP', uri: 'otpauth://totp/x' }))
      if (url.endsWith('/mfa/confirm/')) {
        if (body.code !== '123456') return reply(json({ code: 'mfa_invalid' }, 400))
        state.enabled = true
        return reply(json({ recovery_codes: ['AAAAA-11111', 'BBBBB-22222'] }))
      }
      if (url.endsWith('/password/forgot/')) return reply(json(null, 204))
      if (url.endsWith('/password/reset/')) {
        return reply(options.resetFails ? json({ code: 'invalid_recovery' }, 400) : json(null, 204))
      }
      if (url.endsWith('/api/v1/me/')) {
        const required = Boolean(options.mfaRequired) && !state.enabled
        return reply(
          json({
            membership_id: 'm1', roles: ['PRO'], modules: ['core'], subscription_status: 'active', branches: [{ id: 'b1', name: 'Central' }],
            permissions: required ? [] : ['core.notification.view', 'core.user.view', 'core.user.create'],
            mfa_enrollment_required: required,
          }),
        )
      }
      if (url.endsWith('/employees/') && !init.method) {
        return reply(
          json({
            employees: [{ id: 'm9', display_name: 'Pendiente', status: 'invited', roles: ['CON'], has_pin: false, pin_blocked: false, manageable: false }],
            assignable_roles: ['MES'], invitable_roles: ['ADM', 'CON'],
          }),
        )
      }
      if (init.method) return reply(json({}, 201))
      return reply(json({ status: 'ready', database: 'ok', redis: 'ok' }))
    }),
  )
  return { state, sent: (suffix: string) => calls.filter((c) => c.url.endsWith(suffix)) }
}

function Where() {
  const location = useLocation()
  return <output data-testid="where">{location.pathname + location.hash}</output>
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
const password = () => screen.getByLabelText(es.auth.password, { selector: 'input' })
afterEach(() => vi.restoreAllMocks())

describe('segundo factor al ingresar', () => {
  it('pide el código solo tras la contraseña, la conserva y entra', async () => {
    const server = fakeServer({ needsCode: true })
    const user = renderAt('/ingresar')
    await user.type(await screen.findByLabelText(es.auth.email), 'ana@ejemplo.test')
    expect(screen.queryByLabelText(es.auth.login.code)).toBeNull()
    await user.type(password(), PASSWORD)
    await user.click(screen.getByRole('button', { name: es.auth.login.submit }))
    const code = await screen.findByLabelText(es.auth.login.code)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(password()).toHaveValue(PASSWORD)
    await user.type(code, '000000')
    await user.click(screen.getByRole('button', { name: es.auth.login.submit }))
    expect(await screen.findByRole('alert')).toHaveTextContent(es.auth.errors.mfaInvalid)
    await user.type(screen.getByLabelText(es.auth.login.code), '123456')
    await user.click(screen.getByRole('button', { name: es.auth.login.submit }))
    await waitFor(() => expect(where()).toContain('/app'))
    expect(server.sent('/auth/login/').at(-1)!.body).toMatchObject({ code: '123456' })
  })
})

describe('seguridad de la cuenta', () => {
  it('un propietario sin segundo factor es llevado a activarlo y luego usa el panel', async () => {
    fakeServer({ signedIn: true, mfaRequired: true })
    const user = renderAt('/app/users')
    await screen.findByRole('heading', { name: es.security.title })
    expect(where()).toBe('/seguridad')
    expect(screen.getByRole('alert')).toHaveTextContent(es.security.required)
    await user.click(await screen.findByRole('button', { name: es.security.start }))
    expect(await screen.findByLabelText(es.security.secret)).toHaveTextContent('ABCD EFGH IJKL MNOP')
    await user.type(screen.getByLabelText(es.security.code), '123456')
    await user.click(screen.getByRole('button', { name: es.security.confirm }))
    const list = await screen.findByRole('list', { name: es.security.recoveryList })
    expect(within(list).getAllByRole('listitem')).toHaveLength(2)
    await user.click(screen.getByRole('button', { name: es.security.saved }))
    await user.click(await screen.findByRole('link', { name: es.security.back }))
    await screen.findByRole('navigation', { name: es.shell.restaurantSubtitle })
    expect(screen.queryByText('AAAAA-11111')).toBeNull()
  })

  it('un código erróneo no activa nada', async () => {
    fakeServer({ signedIn: true })
    const user = renderAt('/seguridad')
    await user.click(await screen.findByRole('button', { name: es.security.start }))
    await user.type(await screen.findByLabelText(es.security.code), '999999')
    await user.click(screen.getByRole('button', { name: es.security.confirm }))
    expect(await screen.findByRole('alert')).toHaveTextContent(es.security.invalid)
  })

  it('sin sesión redirige a ingresar', async () => {
    fakeServer()
    renderAt('/seguridad')
    await screen.findByRole('heading', { name: es.auth.login.title })
  })
})

describe('recuperación de contraseña', () => {
  it('pide el enlace y responde de forma neutra', async () => {
    const server = fakeServer()
    const user = renderAt('/ingresar')
    await user.click(await screen.findByRole('link', { name: es.auth.login.forgot }))
    await user.type(screen.getByLabelText(es.auth.email), 'ana@ejemplo.test')
    await user.click(screen.getByRole('button', { name: es.auth.forgot.submit }))
    expect(await screen.findByText(es.auth.forgot.sent)).toHaveAttribute('role', 'status')
    expect(server.sent('/password/forgot/')[0].body).toEqual({ email: 'ana@ejemplo.test' })
  })

  async function fill(user: ReturnType<typeof userEvent.setup>) {
    await user.type(await screen.findByLabelText(es.auth.invitation.newPassword, { selector: 'input' }), PASSWORD)
    await user.type(screen.getByLabelText(es.auth.invitation.repeat, { selector: 'input' }), PASSWORD)
    await user.click(screen.getByRole('button', { name: es.auth.reset.submit }))
  }

  it('restablece con el token y lo retira de la dirección', async () => {
    const server = fakeServer()
    const user = renderAt('/restablecer#token=abc')
    await waitFor(() => expect(where()).toBe('/restablecer'))
    await fill(user)
    await screen.findByRole('heading', { name: es.auth.reset.doneTitle })
    expect(server.sent('/password/reset/')[0].body).toEqual({ token: 'abc', password: PASSWORD })
  })

  it('explica un enlace vencido', async () => {
    fakeServer({ resetFails: true })
    const user = renderAt('/restablecer#token=viejo')
    await fill(user)
    expect(await screen.findByRole('alert')).toHaveTextContent(es.auth.reset.invalid)
  })
})

describe('invitaciones de personal', () => {
  it('invita por correo y reenvía una pendiente', async () => {
    const server = fakeServer({ signedIn: true })
    const user = renderAt('/app/users')
    const form = await screen.findByRole('form', { name: es.users.invite })
    await user.type(within(form).getByLabelText(es.users.name), 'Carla')
    await user.type(within(form).getByLabelText(es.auth.email), 'carla@ejemplo.test')
    await user.click(within(form).getByRole('button', { name: es.users.sendInvitation }))
    expect(await screen.findByText(es.users.invitationSent)).toBeInTheDocument()
    expect(server.sent('/employees/invitations/')[0].body).toEqual({
      full_name: 'Carla', email: 'carla@ejemplo.test', role: 'ADM', branch_id: 'b1',
    })
    const pending = screen.getByRole('listitem', { name: 'Pendiente' })
    await user.click(within(pending).getByRole('button', { name: es.users.resend }))
    await waitFor(() => expect(server.sent('/employees/m9/invitation/')).toHaveLength(1))
  })
})
