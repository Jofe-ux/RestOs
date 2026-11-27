import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { App } from '../App'
import { ApprovalDialog } from '../components/ApprovalDialog'
import { ConnectivityView } from '../components/ConnectivityBanner'
import { DataTable } from '../components/DataTable'
import { PinPad } from '../components/PinPad'
import { TicketCard } from '../components/TicketCard'

describe('PinPad', () => {
  it('entrega el PIN completo una sola vez y se reinicia', async () => {
    const onComplete = vi.fn()
    render(<PinPad length={4} onComplete={onComplete} />)
    for (const d of ['1', '2', '3']) await userEvent.click(screen.getByRole('button', { name: d }))
    expect(onComplete).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: '4' }))
    expect(onComplete).toHaveBeenCalledTimes(1)
    expect(onComplete).toHaveBeenCalledWith('1234')
    expect(document.querySelectorAll('[data-filled="true"]')).toHaveLength(0)
  })
  it('borrar y bloquear', async () => {
    const onComplete = vi.fn()
    const { rerender } = render(<PinPad length={4} onComplete={onComplete} />)
    await userEvent.click(screen.getByRole('button', { name: '9' }))
    expect(document.querySelectorAll('[data-filled="true"]')).toHaveLength(1)
    await userEvent.click(screen.getByRole('button', { name: 'Borrar último dígito' }))
    expect(document.querySelectorAll('[data-filled="true"]')).toHaveLength(0)
    rerender(<PinPad length={4} onComplete={onComplete} disabled />)
    expect(screen.getByRole('button', { name: '1' })).toBeDisabled()
  })
})

describe('ApprovalDialog', () => {
  it('pide PIN, cierra con Escape y no se muestra cerrado', async () => {
    const onApprove = vi.fn()
    const onCancel = vi.fn()
    const { rerender } = render(<ApprovalDialog open={false} title="Anular" summary="x" onApprove={onApprove} onCancel={onCancel} />)
    expect(screen.queryByRole('dialog')).toBeNull()
    rerender(<ApprovalDialog open title="Anular producto" summary="1× Ojo de Bife" onApprove={onApprove} onCancel={onCancel} />)
    expect(screen.getByRole('dialog', { name: 'Anular producto' })).toBeInTheDocument()
    for (const d of ['1', '2', '3', '4']) await userEvent.click(screen.getByRole('button', { name: d }))
    expect(onApprove).toHaveBeenCalledWith('1234')
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onCancel).toHaveBeenCalled()
  })
})

describe('otros componentes', () => {
  it('ConnectivityView: oculto en línea, aviso sin conexión', () => {
    const { rerender, container } = render(<ConnectivityView state="online" />)
    expect(container).toBeEmptyDOMElement()
    rerender(<ConnectivityView state="offline" />)
    expect(screen.getByRole('status')).toHaveTextContent('Sin conexión')
  })
  it('DataTable: filas, vacío e importes a la derecha', () => {
    const { rerender } = render(
      <DataTable columns={[{ key: 'a', header: 'Importe', align: 'right', render: (r: { v: string }) => r.v }]} rows={[{ v: 'Bs 10,00' }]} rowKey={(r) => r.v} />,
    )
    expect(screen.getByText('Bs 10,00').closest('td')).toHaveClass('text-right')
    rerender(<DataTable columns={[{ key: 'a', header: 'Importe', render: () => null }]} rows={[]} rowKey={() => 'x'} empty="Sin datos" />)
    expect(screen.getByText('Sin datos')).toBeInTheDocument()
  })
  it('TicketCard muestra su estado', () => {
    render(
      <TicketCard state="late" title="Mesa 8" elapsed="22:40" reference="#1042">
        <span>Hamburguesa</span>
      </TicketCard>,
    )
    expect(screen.getByRole('article')).toHaveAttribute('data-state', 'late')
  })
})

describe('shell responsive y modo quiosco', () => {
  const renderAt = (path: string) =>
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>
      </QueryClientProvider>,
    )
  it('el menú es un cajón en pantallas pequeñas: se abre y se cierra', async () => {
    const member = { membership_id: 'm1', tenant_id: 't1', name: 'La Terraza' }
    const session = JSON.stringify({ authenticated: true, memberships: [member], current: member })
    vi.stubGlobal(
      'fetch',
      vi.fn((url: string) =>
        Promise.resolve(url.includes('/auth/session/') ? new Response(session) : new Response('{}', { status: 503 })),
      ),
    )
    renderAt('/app/dashboard')
    await screen.findByRole('button', { name: 'Abrir menú' })
    const menu = document.getElementById('main-menu')!
    expect(menu).toHaveAttribute('data-open', 'false')
    expect(menu.className).toContain('-translate-x-full')
    expect(menu.className).toContain('lg:translate-x-0')
    await userEvent.click(screen.getByRole('button', { name: 'Abrir menú' }))
    expect(menu).toHaveAttribute('data-open', 'true')
    await userEvent.click(screen.getByTestId('scrim'))
    expect(menu).toHaveAttribute('data-open', 'false')
  })
  it('el modo quiosco no tiene shell ni menú', () => {
    renderAt('/kiosk/kds')
    expect(document.querySelector('[data-kiosk="kds"]')).not.toBeNull()
    expect(screen.queryByRole('navigation')).toBeNull()
  })
})
