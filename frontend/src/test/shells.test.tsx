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

afterEach(() => vi.restoreAllMocks())

describe('shells de la fase 0', () => {
  it('el shell del restaurante carga con el menú agrupado canónico', () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({ status: 'ready', database: 'ok', redis: 'ok' })))))
    renderAt('/app/dashboard')
    const nav = screen.getByRole('navigation', { name: es.shell.restaurantSubtitle })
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

  it('el shell de superadmin es otro shell (oscuro) con su propio menú', () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({ status: 'ready', database: 'ok', redis: 'ok' })))))
    const { container } = renderAt('/admin/collections')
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
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response(JSON.stringify({ status: 'ready', database: 'ok', redis: 'ok' })))))
    renderAt('/app/dashboard')
    await waitFor(() => expect(screen.getByText(/Conectado/)).toBeInTheDocument())
  })

  it('indica sin conexión si el servidor falla', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.resolve(new Response('{}', { status: 503 }))))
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
