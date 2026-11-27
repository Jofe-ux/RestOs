import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import type { Membership } from '../auth/session'
import es from '../i18n/es.json'

const A: Membership = { membership_id: 'm-a', tenant_id: 't-a', name: 'La Terraza' }
const B: Membership = { membership_id: 'm-b', tenant_id: 't-b', name: 'El Buen Sabor' }
const PASSWORD = 'contrasena-de-prueba-1'

interface Call {
  url: string
  method: string
  body: Record<string, unknown> | null
  csrf: string | null
}

/** Servidor simulado con estado: reproduce el contrato de /api/v1/auth/*. */
function fakeServer(options: { memberships?: Membership[]; loginStatus?: number; loginCode?: string; acceptStatus?: number } = {}) {
  const memberships = options.memberships ?? [A, B]
  const state = { authenticated: false, current: null as Membership | null }
  const calls: Call[] = []
  const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status })

  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init: RequestInit = {}) => {
      const headers = (init.headers ?? {}) as Record<string, string>
      const call: Call = {
        url,
        method: init.method ?? 'GET',
        body: typeof init.body === 'string' ? JSON.parse(init.body) : null,
        csrf: headers['X-CSRFToken'] ?? null,
      }
      calls.push(call)
      if (url.endsWith('/auth/csrf/')) {
        document.cookie = 'csrftoken=token-de-prueba'
        return Promise.resolve(json(null, 204))
      }
      if (url.endsWith('/auth/session/')) {
        return Promise.resolve(
          json({ authenticated: state.authenticated, memberships: state.authenticated ? memberships : [], current: state.current }),
        )
      }
      if (url.endsWith('/auth/login/')) {
        if (options.loginStatus) return Promise.resolve(json({ code: options.loginCode }, options.loginStatus))
        state.authenticated = true
        return Promise.resolve(json({ memberships }))
      }
      if (url.endsWith('/auth/select/')) {
        state.current = memberships.find((m) => m.membership_id === call.body?.membership_id) ?? null
        return Promise.resolve(state.current ? json({}) : json({ code: 'membership_unavailable' }, 403))
      }
      if (url.endsWith('/auth/logout/')) {
        const was = state.authenticated
        state.authenticated = false
        state.current = null
        return Promise.resolve(was ? json(null, 204) : json({}, 401))
      }
      if (url.endsWith('/auth/invitations/accept/')) {
        const status = options.acceptStatus ?? 204
        return Promise.resolve(json({ code: 'invalid_invitation' }, status))
      }
      return Promise.resolve(json({ status: 'ready', database: 'ok', redis: 'ok' }))
    }),
  )
  return { state, calls, to: (suffix: string) => calls.filter((c) => c.url.endsWith(suffix)) }
}

function Where() {
  const location = useLocation()
  return <output data-testid="where">{location.pathname + location.hash}</output>
}

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
        <Where />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { client, user: userEvent.setup() }
}

const where = () => screen.getByTestId('where').textContent

afterEach(() => {
  vi.restoreAllMocks()
  document.cookie = 'csrftoken=; expires=Thu, 01 Jan 1970 00:00:00 GMT'
})

async function signIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(es.auth.email), 'ana@ejemplo.test')
  await user.type(screen.getByLabelText(es.auth.password, { selector: 'input' }), PASSWORD)
  await user.click(screen.getByRole('button', { name: es.auth.login.submit }))
}

describe('acceso al panel', () => {
  it('sin sesión, el panel redirige a ingresar y no muestra el menú', async () => {
    fakeServer()
    renderAt('/app/dashboard')
    await screen.findByRole('heading', { name: es.auth.login.title })
    expect(where()).toBe('/ingresar')
    expect(screen.queryByRole('navigation')).toBeNull()
  })

  it('ingresar con varios restaurantes pide elegir y entra al elegido', async () => {
    const server = fakeServer()
    const { user } = renderAt('/ingresar')
    await signIn(user)
    await screen.findByRole('heading', { name: es.auth.select.title })
    await user.click(screen.getByRole('button', { name: B.name }))
    await screen.findByRole('navigation', { name: es.shell.restaurantSubtitle })
    expect(where()).toBe('/app/dashboard')
    expect(screen.getByTitle(B.name)).toBeInTheDocument()
    expect(server.to('/auth/select/')[0].body).toEqual({ membership_id: B.membership_id }) // el tenant no se envía
    expect(server.calls.filter((c) => c.method === 'POST').every((c) => c.csrf === 'token-de-prueba')).toBe(true)
  })

  it('con un solo restaurante entra directamente', async () => {
    const server = fakeServer({ memberships: [A] })
    const { user } = renderAt('/ingresar')
    await signIn(user)
    await screen.findByRole('navigation', { name: es.shell.restaurantSubtitle })
    expect(server.to('/auth/select/')).toHaveLength(1)
    expect(screen.queryByRole('link', { name: es.auth.changeRestaurant })).toBeNull()
  })

  it.each([
    [401, 'invalid_credentials', es.auth.errors.credentials],
    [401, 'mfa_required', es.auth.errors.mfa],
    [429, '', es.auth.errors.throttled],
    [500, '', es.auth.errors.generic],
  ])('un fallo %s %s se explica y borra la contraseña', async (loginStatus, loginCode, message) => {
    fakeServer({ loginStatus, loginCode })
    const { user } = renderAt('/ingresar')
    await signIn(user)
    expect(await screen.findByRole('alert')).toHaveTextContent(message)
    expect(screen.getByLabelText(es.auth.password, { selector: 'input' })).toHaveValue('')
    expect(where()).toBe('/ingresar')
  })

  it('la contraseña se puede mostrar y ocultar', async () => {
    fakeServer()
    const { user } = renderAt('/ingresar')
    const input = await screen.findByLabelText(es.auth.password, { selector: 'input' })
    expect(input).toHaveAttribute('type', 'password')
    await user.click(screen.getByRole('button', { name: es.auth.showPassword }))
    expect(input).toHaveAttribute('type', 'text')
    expect(screen.getByRole('button', { name: es.auth.hidePassword })).toBeInTheDocument()
  })

  it('cerrar sesión vacía lo cargado y vuelve a ingresar', async () => {
    const server = fakeServer({ memberships: [A] })
    server.state.authenticated = true
    server.state.current = A
    const { user, client } = renderAt('/app/dashboard')
    await screen.findByRole('navigation', { name: es.shell.restaurantSubtitle })
    client.setQueryData(['ventas'], { total: 99 })
    await user.click(screen.getByRole('button', { name: es.auth.logout }))
    await screen.findByRole('heading', { name: es.auth.login.title })
    expect(client.getQueryData(['ventas'])).toBeUndefined()
    expect(server.to('/auth/logout/')).toHaveLength(1)
  })

  it('cambiar de restaurante descarta los datos del anterior', async () => {
    const server = fakeServer()
    server.state.authenticated = true
    server.state.current = A
    const { user, client } = renderAt('/app/dashboard')
    await user.click(await screen.findByRole('link', { name: es.auth.changeRestaurant }))
    client.setQueryData(['ventas'], { total: 99 })
    await user.click(await screen.findByRole('button', { name: B.name }))
    await waitFor(() => expect(screen.getByTitle(B.name)).toBeInTheDocument())
    expect(client.getQueryData(['ventas'])).toBeUndefined()
  })
})

describe('invitación', () => {
  const heading = () => screen.findByRole('heading', { name: es.auth.invitation.title })

  async function fill(user: ReturnType<typeof userEvent.setup>, first: string, second: string) {
    await user.type(screen.getByLabelText(es.auth.invitation.newPassword, { selector: 'input' }), first)
    await user.type(screen.getByLabelText(es.auth.invitation.repeat, { selector: 'input' }), second)
    await user.click(screen.getByRole('button', { name: es.auth.invitation.submit }))
  }

  it('quita el token de la dirección, lo envía y confirma', async () => {
    const server = fakeServer()
    const { user } = renderAt('/invitacion#token=abc123')
    await heading()
    await waitFor(() => expect(where()).toBe('/invitacion'))
    await fill(user, PASSWORD, PASSWORD)
    await screen.findByRole('heading', { name: es.auth.invitation.doneTitle })
    expect(server.to('/auth/invitations/accept/')[0].body).toEqual({ token: 'abc123', password: PASSWORD })
  })

  it('valida longitud y coincidencia sin gastar la invitación', async () => {
    const server = fakeServer()
    const { user } = renderAt('/invitacion#token=abc123')
    await heading()
    await fill(user, 'corta', 'corta')
    expect(screen.getByRole('alert')).toHaveTextContent('12')
    await user.clear(screen.getByLabelText(es.auth.invitation.newPassword, { selector: 'input' }))
    await user.clear(screen.getByLabelText(es.auth.invitation.repeat, { selector: 'input' }))
    await fill(user, PASSWORD, `${PASSWORD}x`)
    expect(screen.getByRole('alert')).toHaveTextContent(es.auth.invitation.mismatch)
    expect(server.to('/auth/invitations/accept/')).toHaveLength(0)
  })

  it('explica una invitación vencida', async () => {
    fakeServer({ acceptStatus: 400 })
    const { user } = renderAt('/invitacion#token=viejo')
    await heading()
    await fill(user, PASSWORD, PASSWORD)
    expect(await screen.findByRole('alert')).toHaveTextContent(es.auth.errors.invitation)
  })

  it('sin token indica que falta el enlace', async () => {
    fakeServer()
    renderAt('/invitacion')
    expect(await screen.findByRole('heading', { name: es.auth.invitation.missingTitle })).toBeInTheDocument()
  })
})
