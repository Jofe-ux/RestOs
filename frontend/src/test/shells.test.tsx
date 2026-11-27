import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import resolveConfig from 'tailwindcss/resolveConfig'
import tailwind from '../../tailwind.config'
import es from '../i18n/es.json'
import { restaurantNav, superadminNav } from '../shells/nav'

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const MEMBER = { membership_id: 'm1', tenant_id: 't1', name: 'La Terraza' }
const ME = { membership_id: 'm1', display_name: 'Ana', roles: ['PRO'], subscription_status: 'active',
  modules: [...new Set(restaurantNav.flatMap((g) => g.items.map((i) => i.module)))],
  permissions: restaurantNav.flatMap((g) => g.items.flatMap((i) => [i.permission].flat())).map((p) => p.replace('*', 'pos.refund')) }

/** Servidor simulado: sesión con restaurante elegido y el estado de salud indicado. */
function stubServer(health: () => Response = () => new Response(JSON.stringify({ status: 'ready', database: 'ok', redis: 'ok' }))) {
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) =>
      Promise.resolve(
        url.includes('/platform/auth/me/')
          ? new Response(JSON.stringify({ email: 'equipo@ejemplo.test', role: 'superadmin', permissions: superadminNav.flatMap((g) => g.items.flatMap((i) => [i.permission].flat())) }))
          : url.includes('/platform/')
            ? new Response('[]')
            : url.includes('/auth/session/')
          ? new Response(JSON.stringify({ authenticated: true, memberships: [MEMBER], current: MEMBER }))
          : url.endsWith('/api/v1/me/')
            ? new Response(JSON.stringify(ME))
            : health(),
      ),
    ),
  )
}

afterEach(() => vi.restoreAllMocks())

describe('shells de la fase 0', () => {
  it('el shell del restaurante carga con el menú agrupado canónico', async () => {
    stubServer()
    renderAt('/app/dashboard')
    const nav = await screen.findByRole('navigation', { name: es.shell.restaurantSubtitle })
    await within(nav).findByText(es.nav.items.dashboard)
    for (const group of restaurantNav) {
      expect(within(nav).getByText(es.nav.groups[group.key as keyof typeof es.nav.groups])).toBeInTheDocument()
      for (const item of group.items) {
        expect(within(nav).getByText(es.nav.items[item.key as keyof typeof es.nav.items])).toBeInTheDocument()
      }
    }
    expect(screen.getByRole('heading', { level: 1, name: es.nav.items.dashboard })).toBeInTheDocument()
    // la entrada activa se resalta
    expect(within(nav).getByRole('link', { name: es.nav.items.dashboard })).toHaveClass('bg-primary-container')
  })

  it('el shell de superadmin es otro shell (oscuro) con su propio menú', async () => {
    stubServer()
    const { container } = renderAt('/admin/collections')
    await screen.findByRole('link', { name: es.nav.items.collections })
    expect(container.querySelector('[data-shell="superadmin"]')).not.toBeNull()
    const nav = screen.getByRole('navigation', { name: es.shell.superadminSubtitle })
    for (const group of superadminNav) {
      for (const item of group.items) {
        expect(within(nav).getByText(es.nav.items[item.key as keyof typeof es.nav.items])).toBeInTheDocument()
      }
    }
    expect(within(nav).queryByText(es.nav.items.pos)).toBeNull() // ningún menú de restaurante en superadmin
  })

  it('muestra el estado del servidor mediante TanStack Query', async () => {
    stubServer()
    renderAt('/app/dashboard')
    await waitFor(() => expect(screen.getByText(/Conectado/)).toBeInTheDocument())
  })

  it('indica sin conexión si el servidor falla', async () => {
    stubServer(() => new Response('{}', { status: 503 }))
    renderAt('/app/dashboard')
    await waitFor(() => expect(screen.getByText(es.shell.backendDown)).toBeInTheDocument())
  })

  it('todas las entradas del menú declaran permiso y módulo (P-30)', () => {
    for (const item of [...restaurantNav, ...superadminNav].flatMap((g) => g.items)) {
      expect(item.permission).toBeTruthy()
      expect(item.module).toBeTruthy()
      expect(item.path).toMatch(/^\/(app|admin)\//)
    }
    const paths = [...restaurantNav, ...superadminNav].flatMap((g) => g.items.map((i) => i.path))
    expect(new Set(paths).size).toBe(paths.length)
  })
})

describe('tokens del sistema visual de Stitch', () => {
  const theme = resolveConfig(tailwind).theme
  it('colores principales de DESIGN.md', () => {
    expect(theme.colors).toMatchObject({ primary: '#006c49', 'primary-container': '#10b981', 'inverse-surface': '#213145', error: '#ba1a1a' })
  })
  it('radios y espaciados de las pantallas', () => {
    expect(theme.borderRadius).toMatchObject({ lg: '0.5rem', xl: '0.75rem', full: '9999px' })
    expect(theme.spacing).toMatchObject({ 'space-xl': '1.5rem', gutter: '1rem' })
  })
})
