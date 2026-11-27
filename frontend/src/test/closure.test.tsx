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
const OWNER = ['core.notification.view', 'core.subscription.view', 'core.settings.view', 'core.data.export', 'core.data.export_personal']

class FakeSocket {
  static OPEN = 1
  static all: FakeSocket[] = []
  readyState = 1
  sent: Record<string, unknown>[] = []
  onopen: (() => void) | null = null
  onmessage: ((e: { data: string }) => void) | null = null
  onclose: ((e: { code: number }) => void) | null = null
  url: string
  constructor(url: string) {
    this.url = url
    FakeSocket.all.push(this)
  }
  send(data: string) {
    this.sent.push(JSON.parse(data))
  }
  close() {
    this.readyState = 3
  }
  push(message: object) {
    this.onmessage?.({ data: JSON.stringify(message) })
  }
}

function fakeServer(options: { permissions?: string[]; status?: string; roles?: string[] } = {}) {
  const calls: { url: string; method: string; body: Record<string, unknown> | null }[] = []
  const json = (body: unknown, status = 200) => new Response(status === 204 ? null : JSON.stringify(body), { status })
  vi.stubGlobal('WebSocket', FakeSocket)
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string, init: RequestInit = {}) => {
      const method = init.method ?? 'GET'
      calls.push({ url, method, body: typeof init.body === 'string' ? JSON.parse(init.body) : null })
      const reply = (r: Response) => Promise.resolve(r)
      if (url.endsWith('/auth/csrf/')) return reply(json(null, 204))
      if (url.endsWith('/platform/auth/me/')) {
        return reply(
          json({
            email: 'x@ejemplo.test', role: 'superadmin',
            permissions: ['platform.subscription.view', 'platform.subscription.manage', 'platform.payment.register', 'platform.identity.reset_mfa'],
          }),
        )
      }
      if (url.endsWith('/auth/session/')) return reply(json({ authenticated: true, via: 'password', memberships: [CURRENT], current: CURRENT }))
      if (url.endsWith('/api/v1/me/')) {
        return reply(
          json({
            membership_id: 'm1', roles: options.roles ?? ['PRO'], modules: ['core'], branches: [{ id: 'b1', name: 'Central' }],
            permissions: options.permissions ?? OWNER, subscription_status: options.status ?? 'active',
          }),
        )
      }
      if (url.includes('/auth/mfa/recovery-codes/')) return reply(json({ recovery_codes: ['NUEVO-00001'] }))
      if (url.endsWith('/auth/mfa/')) return reply(json({ enabled: true, recovery_left: 2 }))
      if (method !== 'GET') return reply(json({}, 201))
      if (url.endsWith('/api/v1/subscription/')) {
        return reply(
          json({
            status: options.status ?? 'restricted', plan_name: 'Básico', current_period_end: '2027-01-01', grace_until: null,
            payment_reports: [{ id: 'r1', amount: '10.00', currency: 'BOB', paid_on: '2027-01-02', reference: 'R-1', status: 'rejected', resolution_note: 'No llegó' }],
            grace_extensions: [{ id: 'g1', reason: 'banco', status: 'approved', extra_days: 5 }],
          }),
        )
      }
      if (url.endsWith('/api/v1/notifications/')) {
        return reply(json({ unread: 1, notifications: [{ id: 'n1', created_at: '2027-01-01T10:00:00Z', title: 'Vence pronto', body: 'El 5', severity: 'warning', read: false }] }))
      }
      if (url.includes('/api/v1/export/')) return reply(json({ restaurant: { slug: 'la-terraza' } }))
      if (url.includes('platform/payment-reports/')) return reply(json([{ id: 'r9', subscription_id: 's1', amount: '99.00', currency: 'BOB', paid_on: '2027-01-02', reference: 'DEP-9' }]))
      if (url.includes('platform/grace-requests/')) return reply(json([{ id: 'g9', subscription_id: 's1', reason: 'Pido plazo', applies_to_period_end: '2027-01-01' }]))
      if (url.includes('/platform/')) return reply(json([]))
      return reply(json({ status: 'ready', database: 'ok', redis: 'ok' }))
    }),
  )
  return {
    calls,
    sent: (suffix: string, method = 'POST') => calls.filter((c) => c.url.endsWith(suffix) && c.method === method),
    gets: (part: string) => calls.filter((c) => c.url.includes(part) && c.method === 'GET'),
  }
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
  vi.unstubAllGlobals()
  FakeSocket.all = []
  localStorage.clear()
  forgetBranches()
  setActiveBranch(null)
})

describe('mi suscripción', () => {
  it('desde el aviso se llega a reportar un pago y pedir gracia', async () => {
    const server = fakeServer({ status: 'restricted' })
    const user = renderAt('/app/notifications')
    await user.click(await screen.findByRole('link', { name: es.subscriptionPage.go }))
    const form = await screen.findByRole('form', { name: es.subscriptionPage.report })
    await user.type(within(form).getByLabelText(es.subscriptionPage.amount), '150')
    await user.type(within(form).getByLabelText(es.admin.payments.reference), 'DEP-1')
    await user.click(within(form).getByRole('button', { name: es.subscriptionPage.send }))
    await waitFor(() => expect(server.sent('/payment-reports/')[0].body).toMatchObject({ amount: '150', currency: 'BOB', reference: 'DEP-1' }))
    expect(within(screen.getByRole('listitem', { name: 'R-1' })).getByText(es.subscriptionPage.state.rejected)).toBeInTheDocument()
    const grace = screen.getByRole('form', { name: es.subscriptionPage.extension })
    await user.type(within(grace).getByLabelText(es.admin.reason), 'El banco tardó')
    await user.click(within(grace).getByRole('button', { name: es.subscriptionPage.ask }))
    await waitFor(() => expect(server.sent('/grace-extensions/')[0].body).toEqual({ reason: 'El banco tardó' }))
  })

  it('sin permiso no pide nada', async () => {
    const server = fakeServer({ permissions: ['core.notification.view'] })
    renderAt('/app/subscription')
    expect(await screen.findByRole('alert')).toHaveTextContent(es.subscriptionPage.forbidden)
    expect(server.gets('/api/v1/subscription/')).toHaveLength(0)
  })
})

describe('portal restringido', () => {
  it.each(['suspended', 'cancelled'])('con la cuenta %s un empleado no ve el panel', async (status) => {
    fakeServer({ status, roles: ['MES'], permissions: ['core.notification.view'] })
    renderAt('/app/notifications')
    expect(await screen.findByRole('heading', { name: es.subscriptionPage.blockedTitle })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: es.nav.items.notifications })).toBeNull()
    expect(screen.queryByRole('link', { name: es.nav.items.notifications })).toBeNull()
  })

  it('el propietario sigue dentro para ver y pagar', async () => {
    fakeServer({ status: 'suspended' })
    renderAt('/app/subscription')
    expect(await screen.findByRole('form', { name: es.subscriptionPage.report })).toBeInTheDocument()
  })
})

describe('notificaciones en vivo', () => {
  it('marca como leída y, ante un hueco, pide reanudar antes de aplicar', async () => {
    const server = fakeServer()
    const user = renderAt('/app/notifications')
    const item = await screen.findByRole('listitem', { name: 'Vence pronto' })
    await user.click(within(item).getByRole('button', { name: es.notifications.markRead }))
    await waitFor(() => expect(server.sent('/notifications/n1/read/')).toHaveLength(1))
    const socket = FakeSocket.all.at(-1)!
    socket.onopen?.()
    expect(socket.sent).toContainEqual({ type: 'subscribe', channel: 'tenant' })
    const before = server.gets('/api/v1/notifications/').length
    socket.push({ type: 'notification.created', seq: 10 })
    await waitFor(() => expect(server.gets('/api/v1/notifications/').length).toBeGreaterThan(before))
    const afterFirst = server.gets('/api/v1/notifications/').length
    socket.push({ type: 'notification.created', seq: 12 }) // falta el 11
    expect(socket.sent.at(-1)).toEqual({ type: 'resume', channel: 'tenant', after: 10 })
    socket.push({ type: 'notification.created', seq: 10 }) // repetido: se ignora
    expect(server.gets('/api/v1/notifications/')).toHaveLength(afterFirst)
    socket.push({ type: 'notification.created', seq: 11 })
    socket.push({ type: 'notification.created', seq: 12 })
    socket.push({ type: 'resumed', head: 12, more: false })
    await waitFor(() => expect(server.gets('/api/v1/notifications/').length).toBeGreaterThan(afterFirst))
  })
})

describe('exportación', () => {
  it('descarga el archivo; los datos personales exigen motivo', async () => {
    const server = fakeServer()
    const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    URL.createObjectURL = vi.fn(() => 'blob:x')
    URL.revokeObjectURL = vi.fn()
    const user = renderAt('/app/settings')
    const form = await screen.findByRole('form', { name: es.exportData.title })
    await user.click(within(form).getByRole('checkbox', { name: es.exportData.personal }))
    await user.type(within(form).getByLabelText(es.admin.reason), 'Auditoría laboral')
    await user.click(within(form).getByRole('button', { name: es.exportData.download }))
    await screen.findByText(es.exportData.done)
    expect(server.gets('/export/')[0].url).toContain('include_personal=1&reason=')
    expect(click).toHaveBeenCalled()
  })
})

describe('consola: solicitudes y cuentas', () => {
  it('verifica un pago y aprueba una extensión', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/collections')
    const report = await screen.findByRole('listitem', { name: 'DEP-9' })
    await user.click(within(report).getByRole('button', { name: es.admin.requests.verify }))
    await waitFor(() => expect(server.sent('/payment-reports/r9/verify/')[0].body).toEqual({ method: 'transfer' }))
    const grace = screen.getByRole('listitem', { name: 'Pido plazo' })
    await user.click(within(grace).getByRole('button', { name: es.admin.requests.approve }))
    await user.click(within(grace).getByRole('button', { name: es.admin.actions.confirm }))
    await waitFor(() => expect(server.sent('/grace-requests/g9/approve/')[0].body).toEqual({ extra_days: 7 }))
  })

  it('restablecer el segundo factor exige declarar la verificación', async () => {
    const server = fakeServer()
    const user = renderAt('/admin/accounts')
    const form = await screen.findByRole('form', { name: es.admin.accounts.title })
    const submit = within(form).getByRole('button', { name: es.admin.accounts.submit })
    await user.type(within(form).getByLabelText(es.auth.email), 'ana@ejemplo.test')
    await user.type(within(form).getByLabelText(es.admin.accounts.reason), 'Llamada verificada')
    expect(submit).toBeDisabled()
    await user.click(within(form).getByRole('checkbox', { name: es.admin.accounts.verified }))
    await user.click(submit)
    await waitFor(() => expect(server.sent('/identities/reset-second-factor/')[0].body).toEqual({ email: 'ana@ejemplo.test', reason: 'Llamada verificada' }))
  })

  it('genera códigos de respaldo nuevos', async () => {
    const server = fakeServer()
    const user = renderAt('/seguridad')
    await user.type(await screen.findByLabelText(es.security.code), '123456')
    await user.click(screen.getByRole('button', { name: es.security.regenerate }))
    expect(await screen.findByText('NUEVO-00001')).toBeInTheDocument()
    expect(server.sent('/mfa/recovery-codes/')[0].body).toEqual({ code: '123456' })
  })
})
