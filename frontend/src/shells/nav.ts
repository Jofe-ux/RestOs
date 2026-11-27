// Navegación canónica (docs/MATRIZ_ROLES_PERMISOS.md §7). Cada entrada declara el permiso que la hace visible
// (basta uno de la lista) y el módulo que la habilita. Los códigos existen en el catálogo del backend.
export interface NavItem {
  key: string
  icon: string
  path: string
  permission: string | string[]
  module: string
}

export interface NavGroup {
  key: string
  items: NavItem[]
}

export const restaurantNav: NavGroup[] = [
  {
    key: 'operations',
    items: [
      { key: 'dashboard', icon: 'dashboard', path: '/app/dashboard', permission: 'reports.sales.view', module: 'reports' },
      { key: 'pos', icon: 'point_of_sale', path: '/app/pos', permission: ['pos.payment.create', 'pos.account.view'], module: 'pos' },
      { key: 'tables', icon: 'table_restaurant', path: '/app/tables', permission: 'floor.table.view', module: 'floor' },
      { key: 'layoutEditor', icon: 'floor', path: '/app/layout-editor', permission: 'floor.layout.manage', module: 'floor' },
      { key: 'reservations', icon: 'event_seat', path: '/app/reservations', permission: 'reservations.reservation.view', module: 'reservations' },
      { key: 'delivery', icon: 'two_wheeler', path: '/app/delivery', permission: 'delivery.order.view', module: 'delivery' },
      { key: 'kds', icon: 'skillet', path: '/app/kds', permission: 'kds.ticket.view', module: 'kds' },
    ],
  },
  {
    key: 'culinary',
    items: [
      { key: 'menu', icon: 'menu_book', path: '/app/menu', permission: 'menu.catalog.view', module: 'menu' },
      { key: 'inventory', icon: 'inventory_2', path: '/app/inventory', permission: 'inventory.stock.view', module: 'inventory' },
      { key: 'recipes', icon: 'receipt_long', path: '/app/recipes', permission: 'inventory.recipe.view', module: 'inventory' },
      { key: 'purchasing', icon: 'local_shipping', path: '/app/purchasing', permission: 'purchasing.po.view', module: 'purchasing' },
    ],
  },
  {
    key: 'customers',
    items: [
      { key: 'crm', icon: 'loyalty', path: '/app/crm', permission: 'crm.customer.view', module: 'crm' },
      { key: 'notifications', icon: 'campaign', path: '/app/notifications', permission: 'core.notification.view', module: 'core' },
    ],
  },
  {
    key: 'finance',
    items: [
      { key: 'financialReports', icon: 'monitoring', path: '/app/financial-reports', permission: 'reports.financial.view', module: 'reports' },
      { key: 'expenses', icon: 'receipt', path: '/app/expenses', permission: 'expenses.expense.view', module: 'expenses' },
      { key: 'cashOpening', icon: 'lock_open', path: '/app/cash-opening', permission: 'pos.session.open', module: 'pos' },
      { key: 'cashClosing', icon: 'lock_clock', path: '/app/cash-closing', permission: ['pos.session.close', 'pos.session.view'], module: 'pos' },
      { key: 'approvals', icon: 'verified_user', path: '/app/approvals', permission: '*.authorize', module: 'core' },
      { key: 'printers', icon: 'print', path: '/app/printers', permission: 'printing.printer.view', module: 'pos' },
      { key: 'users', icon: 'group', path: '/app/users', permission: 'core.user.view', module: 'core' },
      { key: 'audit', icon: 'history', path: '/app/audit', permission: 'core.audit.view', module: 'core' },
      { key: 'settings', icon: 'settings', path: '/app/settings', permission: 'core.settings.view', module: 'core' },
      { key: 'subscription', icon: 'workspace_premium', path: '/app/subscription', permission: 'core.subscription.view', module: 'core' },
    ],
  },
]

/** Solo pantallas que existen. Métricas, MRR y add-ons llegan con sus funciones (RF-PLT-14). */
export const superadminNav: NavGroup[] = [
  {
    key: 'tenants',
    items: [
      { key: 'clients', icon: 'apartment', path: '/admin/clients', permission: 'platform.tenant.view', module: 'platform' },
      { key: 'onboarding', icon: 'domain_add', path: '/admin/onboarding', permission: 'platform.tenant.create', module: 'platform' },
      { key: 'collections', icon: 'pending_actions', path: '/admin/collections', permission: 'platform.subscription.view', module: 'platform' },
    ],
  },
  {
    key: 'saasConfig',
    items: [
      { key: 'plans', icon: 'price_change', path: '/admin/plans', permission: 'platform.plan.view', module: 'platform' },
      { key: 'globalAudit', icon: 'shield', path: '/admin/audit', permission: 'platform.audit.view', module: 'platform' },
      { key: 'accounts', icon: 'lock_reset', path: '/admin/accounts', permission: 'platform.identity.reset_mfa', module: 'platform' },
    ],
  },
]

export function staffNav(permissions: string[]): NavGroup[] {
  return superadminNav
    .map((g) => ({ ...g, items: g.items.filter((i) => [i.permission].flat().some((p) => permissions.includes(p))) }))
    .filter((g) => g.items.length > 0)
}
