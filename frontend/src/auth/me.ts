import { useQuery } from '@tanstack/react-query'
import { apiGet } from '../api/client'
import type { NavGroup, NavItem } from '../shells/nav'
import { useSession } from './session'

export interface Me {
  membership_id: string
  display_name: string
  roles: string[]
  permissions: string[]
  modules: string[]
  subscription_status: string | null
  branches: { id: string; name: string }[]
  mfa_enrollment_required?: boolean
}

/** Permisos de la membresía activa. Solo sirven para mostrar u ocultar: el servidor verifica siempre. */
export function useMe(enabled = true) {
  const membership = useSession().data?.current?.membership_id
  return useQuery({
    queryKey: ['me', membership],
    queryFn: () => apiGet<Me>('/api/v1/me/'),
    enabled: enabled && Boolean(membership),
    staleTime: 30_000,
    retry: 1,
  })
}

export function canSee(item: NavItem, me: Me): boolean {
  if (item.module !== 'core' && !me.modules.includes(item.module)) return false
  return [item.permission].flat().some((wanted) =>
    wanted.startsWith('*.') ? me.permissions.some((p) => p.endsWith(wanted.slice(1))) : me.permissions.includes(wanted),
  )
}

/** Menú visible: sin grupos vacíos. Mientras no se conocen los permisos no se muestra ninguna entrada. */
export function visibleNav(groups: NavGroup[], me: Me | undefined): NavGroup[] {
  if (!me) return []
  return groups.map((g) => ({ ...g, items: g.items.filter((i) => canSee(i, me)) })).filter((g) => g.items.length > 0)
}
