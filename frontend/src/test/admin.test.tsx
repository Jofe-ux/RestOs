import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, useLocation } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import es from '../i18n/es.json'

const ALL = [
  'platform.tenant.view', 'platform.tenant.create', 'platform.tenant.manage', 'platform.plan.view', 'platform.plan.manage',
  'platform.subscription.view', 'platform.subscription.manage', 'platform.payment.register', 'platform.payment.void', 'platform.audit.view',
]
const BILLING = ['platform.subscription.view', 'platform.payment.register', 'platform.payment.void']
const SUB = {
  id: 's1', tenant_id: 'tenant-0001', plan_id: 'p1', plan_name: 'Básico', status: 'active', billing_cycle: 'monthly',
  billing_currency: 'BOB', current_period_start: '2027-01-01', current_period_end: '2027-02-01', grace_until: null,
  trial_ends_on: null, status_reason: '',
}
const TENANT = {
  id: 'tenant-0001', slug: 'la-terraza', trade_name: 'La Terraza', status: 'active', currency: 'BOB', timezone: 'America/La_Paz',
  subscription: SUB, modules: ['floor'], limit_overrides: {}, provisioning_status: 'completed',
}
const MODULES = [
  { code: 'core', name: 'Núcleo', depends_on: [], is_core: true },
  { code: 'floor', name: 'Salón', depends_on: ['core'], is_core: false },
  { code: 'menu', name: 'Menú', depends_on: ['core'], is_core: false },
  { code: 'orders', name: 'Pedidos', depends_on: ['floor', 'menu'], is_core: false },
]
const PLANS = [
  { id: 'p1', name: 'Básico', is_active: true, trial_days: 14, sort: 0, modules: [], limits: {}, prices: [] },
  { id: 'p2', name: 'Pro', is_active: true, trial_days: 0, sort: 1, modules: [], limits: {}, prices: [] },
]
const PAYMENT = {
  id: 'pay1', amount: '100.00', currency: 'BOB', method: 'qr', reference: 'R-1', paid_on: '2027-01-01',
  period_start: '2027-01-01', period_end: '2027-02-01', voided_at: null, void_reason: '',
}

interface Options {
  permissions?: string[]
  signedOut?: boolean
  fail?: { path: string; status: number; body: unknown }
}

function fakeServer(options: Options = {}) {
  const state = { signedIn: !options.signedOut }
  const calls: { url: string; method: string; body: Record<string, unknown> | null; headers: Record<string, string> }[] = []
  const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET'
      calls.push({ url, method, body: typeof init.body === 'string' ? JSON.parse(init.body) : null, headers: (init.headers ?? {}) as Record<string, string> })
      const reply = (r: Response) => Promise.resolve(r)
      const me = { email: 'equipo@ejemplo.test', role: 'superadmin', permissions: options.permissions ?? ALL }
      if (options.fail && method !== 'GET' && url.endsWith(options.fail.path)) return reply(json(options.fail.body, options.fail.status))
      if (url.endsWith('/auth/csrf/')) return reply(json(null, 204))
      if (url.endsWith('/platform/auth/me/')) return reply(state.signedIn ? json(me) : json({}, 401))
      if (url.endsWith('/platform/auth/login/')) {
        const body = JSON.parse(String(init.body))
        if (body.code !== '123456') return reply(json({ code: 'invalid_credentials' }, 401))
        state.signedIn = true
        return reply(json(me))
      }
      if (url.endsWith('/platform/auth/logout/')) {
        state.signedIn = false
        return reply(json(null, 204))
      }
      if (method !== 'GET') {
        if (url.endsWith('/platform/tenants/')) return reply(json({ tenant_id: TENANT.id }, 201))
        if (url.endsWith('/platform/plans/')) return reply(json({ ...PLANS[0], id: 'p3', name: 'Nuevo' }, 201))
        return reply(json({}, 200))
      }
      const path = url.split('/api/v1/platform/')[1] ?? ''
      if (path.startsWith('tenants/?')) return reply(json([TENANT]))
      if (path === `tenants/${TENANT.id}/`) return reply(json(TENANT))
      if (path === 'modules/') return reply(json(MODULES))
      if (path.startsWith('payment-reports/') || path.startsWith('grace-requests/')) return reply(json([]))
      if (path === 'plans/') return reply(json(PLANS))
      if (path.startsWith('subscriptions/?')) return reply(json([SUB]))
      if (path === 'subscriptions/s1/') return reply(json(SUB))
      if (path.startsWith('subscriptions/s1/payments/')) return reply(json([PAYMENT]))
      if (path === 'billing-policies/') {
        return reply(json([{ id: 'pol', name: 'Defecto', grace_days: 7, notice_days: [7], post_grace_mode: 'restricted', restriction_cutoff_local: '04:00', is_default: true }]))
      }
      if (path.startsWith('audit/')) return reply(json([{ id: 'a1', created_at: '2027-01-01T10:00:00Z', actor: 'platform:x', action: 'tenant.provision', tenant_id: null, reason: '' }]))
      return reply(json({ status: 'ready', database: 'ok', redis: 'ok' }))
    }),
  )
  return { sent: (suffix: string, method = 'POST') => calls.filter((c) => c.url.endsWith(suffix) && c.method === method) }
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
const region = (name: string) => screen.findByRole('region', { name })
afterEach(() => vi.restoreAllMocks())

describe('acceso a la consola', () => {
  it('sin sesión redirige, exige el código y entra a la primera pantalla; al salir vuelve', async () => {
    const server = fakeServer({ signedOut: true })
    const user = renderAt('/admin/collections')
    await screen.findByRole('heading', { name: es.admin.login.title })
    await user.type(screen.getByLabelText(es.auth.email), 'equipo@ejemplo.test')
    await user.type(screen.getByLabelText(es.auth.password, { selector: 'input' }), 'contrasena-de-prueba')
    await user.type(screen.getByLabelText(es.auth.login.code), '000000')
    await user.click(screen.getByRole('button', { name: es.auth.login.submit }))
    expect(await screen.findByRole('alert')).toHaveTextContent(es.admin.login.invalid)
    expect(screen.getByLabelText(es.auth.password, { selector: 'input' })).toHaveValue('')
    await user.type(screen.getByLabelText(es.auth.password, { selector: 'input' }), 'contrasena-de-prueba')
    await user.type(screen.getByLabelText(es.auth.login.code), '123456')
    await user.click(screen.getByRole('button', { name: es.auth.login.submit }))
    await waitFor(() => expect(where()).toBe('/admin/clients'))
    expect(server.sent('/platform/auth/login/').at(-1)!.body).toMatchObject({ code: '123456' })
    await user.click(screen.getByRole('button', { name: es.auth.logout }))
    await screen.findByRole('heading', { name: es.admin.login.title })
  })

  it('cobranza solo ve cobranza', async () => {
    fakeServer({ permissions: BILLING })
    renderAt('/admin')
    await waitFor(() => expect(where()).toBe('/admin/collections'))
    const nav = screen.getByRole('navigation', { name: es.shell.superadminSubtitle })
    expect(within(nav).getAllByRole('link').map((l) => l.getAttribute('href'))).toEqual(['/admin/collections'])
    expect(screen.queryByRole('region', { name: es.admin.policy.title })).toBeNull()
  })
})

describe('restaurantes', () => {
  it('lista, abre el detalle y cambia un módulo y un límite', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/clients')
    await user.click(await screen.findByRole('link', { name: 'La Terraza' }))
    const modules = await region(es.admin.tenants.modules)
    await user.click(await within(modules).findByRole('checkbox', { name: 'Menú' }))
    await waitFor(() => expect(server.sent('/tenants/tenant-0001/modules/menu/', 'PUT')).toHaveLength(1))
    await user.click(within(modules).getByRole('checkbox', { name: 'Salón' }))
    await waitFor(() => expect(server.sent('/modules/floor/', 'DELETE')).toHaveLength(1))
    const limits = await region(es.admin.tenants.limits)
    await user.type(within(limits).getByLabelText(es.admin.limits.max_branches), '5')
    await user.click(within(limits).getByRole('button', { name: es.users.save }))
    await waitFor(() => expect(server.sent('/limits/', 'PUT')[0].body).toEqual({ limits: { max_branches: 5 } }))
  })

  it('muestra el motivo del servidor cuando rechaza', async () => {
    fakeServer({ fail: { path: '/modules/menu/', status: 409, body: { code: 'module_error', message: 'El plan no incluye el módulo.' } } })
    const user = renderAt('/admin/clients/tenant-0001')
    await user.click(await screen.findByRole('checkbox', { name: 'Menú' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('El plan no incluye el módulo.')
  })

  it('el alta propone el identificador y reintenta con la misma clave', async () => {
    const server = fakeServer({ fail: { path: '/platform/tenants/', status: 500, body: {} } })
    const user = renderAt('/admin/onboarding')
    await user.type(await screen.findByLabelText(es.admin.onboarding.name), 'Café Ñandú')
    expect(screen.getByLabelText(es.admin.onboarding.slug)).toHaveValue('cafe-nandu')
    await user.type(screen.getByLabelText(es.admin.onboarding.owner), 'Ana')
    await user.type(screen.getByLabelText(es.admin.onboarding.email), 'ana@ejemplo.test')
    const submit = screen.getByRole('button', { name: es.admin.onboarding.submit })
    await waitFor(() => expect(submit).toBeEnabled())
    await user.click(submit)
    await screen.findByRole('alert')
    await user.click(submit)
    await waitFor(() => expect(server.sent('/platform/tenants/')).toHaveLength(2))
    const [first, second] = server.sent('/platform/tenants/')
    expect(first.headers['Idempotency-Key']).toBeTruthy()
    expect(second.headers['Idempotency-Key']).toBe(first.headers['Idempotency-Key'])
    expect(first.body).toMatchObject({ slug: 'cafe-nandu', plan_id: 'p1', admin_email: 'ana@ejemplo.test', trial: true })
  })
})

describe('cobranza', () => {
  it('registra un pago en la moneda de la suscripción y anula con motivo', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/collections/s1')
    const form = await screen.findByRole('form', { name: es.admin.payments.register })
    await user.type(within(form).getByLabelText('Importe (BOB)'), '150')
    await user.type(within(form).getByLabelText(es.admin.payments.reference), 'R-2')
    await user.click(within(form).getByRole('button', { name: es.admin.payments.register }))
    await waitFor(() => expect(server.sent('/payments/')[0].body).toMatchObject({ amount: '150', currency: 'BOB', reference: 'R-2' }))
    const payment = await screen.findByRole('listitem', { name: 'R-1' })
    await user.click(within(payment).getByRole('button', { name: es.admin.payments.void }))
    await user.type(within(payment).getByLabelText(es.admin.reason), 'comprobante falso')
    await user.click(within(payment).getByRole('button', { name: es.admin.payments.confirmVoid }))
    await waitFor(() => expect(server.sent('/payments/pay1/void/')[0].body).toEqual({ reason: 'comprobante falso' }))
  })

  it('suspender pide motivo y explica el efecto antes de actuar', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/collections/s1')
    await user.click(await screen.findByRole('button', { name: es.admin.actions.suspend }))
    expect(screen.getByText(es.admin.actions.suspendHint)).toBeInTheDocument()
    expect(server.sent('/suspend/')).toHaveLength(0)
    const form = screen.getByRole('form', { name: es.admin.actions.suspend })
    await user.type(within(form).getByLabelText(es.admin.reason), 'mora')
    await user.click(within(form).getByRole('button', { name: es.admin.actions.confirm }))
    await waitFor(() => expect(server.sent('/subscriptions/s1/suspend/')[0].body).toEqual({ reason: 'mora' }))
  })

  it('cobranza registra pagos pero no puede suspender', async () => {
    fakeServer({ permissions: BILLING })
    renderAt('/admin/collections/s1')
    await screen.findByRole('form', { name: es.admin.payments.register })
    expect(screen.queryByRole('button', { name: es.admin.actions.suspend })).toBeNull()
  })

  it('cambia la política de vencimiento', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/collections')
    const policy = await region(es.admin.policy.title)
    const grace = within(policy).getByLabelText(es.admin.policy.grace)
    await user.clear(grace)
    await user.type(grace, '10')
    await user.click(within(policy).getByRole('button', { name: es.users.save }))
    await waitFor(() => expect(server.sent('/billing-policies/pol/', 'PATCH')[0].body).toEqual({ grace_days: 10, post_grace_mode: 'restricted' }))
  })
})

describe('planes y auditoría', () => {
  it('al marcar un módulo incluye sus dependencias y al quitarlas retira el dependiente', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/plans')
    await user.click(await screen.findByRole('button', { name: es.admin.plans.new }))
    const form = await screen.findByRole('form', { name: es.admin.plans.form })
    const box = (name: string) => within(form).getByRole('checkbox', { name })
    await user.click(box('Pedidos'))
    expect(box('Salón')).toBeChecked()
    expect(box('Menú')).toBeChecked()
    await user.click(box('Menú'))
    expect(box('Pedidos')).not.toBeChecked()
    await user.click(box('Pedidos'))
    await user.type(within(form).getByLabelText(es.admin.plans.name), 'Nuevo')
    await user.click(within(form).getByRole('button', { name: es.admin.plans.save }))
    await waitFor(() => expect(server.sent('/platform/plans/')).toHaveLength(1))
    const body = server.sent('/platform/plans/')[0].body as { modules: { module: string }[] }
    expect(body.modules.map((m) => m.module).sort()).toEqual(['floor', 'menu', 'orders'])
    expect(await screen.findByRole('form', { name: es.admin.plans.price })).toBeInTheDocument()
  })

  it('muestra la auditoría', async () => {
    fakeServer()
    renderAt('/admin/audit')
    expect(await screen.findByText('tenant.provision')).toBeInTheDocument()
  })
})
