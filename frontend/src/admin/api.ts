// Contrato de /api/v1/platform/ (backend/openapi.yml).
const BASE = '/api/v1/platform'
export const url = (path: string) => `${BASE}/${path}`

export interface Staff {
  email: string
  role: string
  permissions: string[]
}

export interface Subscription {
  id: string
  tenant_id: string
  plan_id: string
  plan_name: string
  status: string
  billing_cycle: 'monthly' | 'annual'
  billing_currency: string
  current_period_start: string
  current_period_end: string
  grace_until: string | null
  trial_ends_on: string | null
  status_reason: string
}

export interface Tenant {
  id: string
  slug: string
  trade_name: string
  status: string
  currency: string
  timezone: string
  subscription: Subscription | null
}

export interface TenantDetail extends Tenant {
  modules: string[]
  limit_overrides: Record<string, number | null>
  provisioning_status: string | null
}

export interface ModuleInfo {
  code: string
  name: string
  depends_on: string[]
  is_core: boolean
}

export interface PlanModule {
  module: string
  included: boolean
  addon_price: string | null
}

export interface Plan {
  id: string
  name: string
  is_active: boolean
  trial_days: number
  sort: number
  modules: PlanModule[]
  limits: Record<string, number | null>
  prices: { billing_cycle: string; currency: string; amount: string; valid_from: string }[]
}

export interface Payment {
  id: string
  amount: string
  currency: string
  method: string
  reference: string
  paid_on: string
  period_start: string
  period_end: string
  voided_at: string | null
  void_reason: string
}

export interface Policy {
  id: string
  name: string
  grace_days: number
  notice_days: number[]
  post_grace_mode: 'restricted' | 'suspended'
  restriction_cutoff_local: string
  is_default: boolean
}

export interface AuditEntry {
  id: string
  created_at: string
  actor: string
  action: string
  tenant_id: string | null
  reason: string
}

export const PAGE_SIZE = 50
export const LIMIT_KEYS = ['max_branches', 'max_users', 'max_pos_terminals', 'max_kds_screens', 'storage_mb', 'qr_orders_month'] as const
export const STATUSES = ['trialing', 'active', 'grace', 'restricted', 'expired_trial', 'suspended', 'cancelled'] as const
