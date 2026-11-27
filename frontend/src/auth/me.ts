import { useQuery } from '@tanstack/react-query'
import { ApiError, apiGet, setActiveBranch } from '../api/client'
import { chooseBranch, useActiveBranch } from './branch'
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
  const branch = useActiveBranch(membership)
  return useQuery({
    queryKey: ['me', membership, branch],
    queryFn: async () => {
      setActiveBranch(branch)
      try {
        return await apiGet<Me>('/api/v1/me/')
      } catch (error) {
        // La sucursal recordada ya no es de esta persona: se descarta y se vuelve a preguntar.
        if (branch && error instanceof ApiError && error.status === 403) chooseBranch(membership!, null)
        throw error
      }
    },
    // Al cambiar de sucursal se conserva lo anterior hasta tener lo nuevo (el menú no parpadea).
    placeholderData: (previous) => previous,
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
