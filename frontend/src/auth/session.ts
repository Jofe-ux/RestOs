import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { ApiError, apiGet, apiPost, setActiveBranch } from '../api/client'

export interface Membership {
  membership_id: string
  tenant_id: string
  name: string
}

export interface SessionState {
  authenticated: boolean
  via?: 'password' | 'pin' | null
  memberships: Membership[]
  current: Membership | null
}

export const ANONYMOUS: SessionState = { authenticated: false, memberships: [], current: null }
const KEY = ['session']

async function fetchSession(): Promise<SessionState> {
  try {
    return await apiGet<SessionState>('/api/v1/auth/session/')
  } catch (error) {
    // El servidor revocó la sesión (membresía o restaurante ya no válidos).
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) return ANONYMOUS
    throw error
  }
}

export function useSession() {
  return useQuery({ queryKey: KEY, queryFn: fetchSession, retry: 1, staleTime: 30_000 })
}

/** Acciones de sesión. Al cambiar de identidad o restaurante se descarta TODO lo cargado antes. */
export function useSessionActions() {
  const client = useQueryClient()

  const reload = useCallback(async () => {
    setActiveBranch(null)
    client.removeQueries({ predicate: (query) => query.queryKey[0] !== KEY[0] })
    return client.fetchQuery({ queryKey: KEY, queryFn: fetchSession, staleTime: 0 })
  }, [client])

  const select = useCallback(
    async (membershipId: string) => {
      await apiPost('/api/v1/auth/select/', { membership_id: membershipId })
      return reload()
    },
    [reload],
  )

  const login = useCallback(
    async (email: string, password: string, code = '') => {
      const { memberships } = await apiPost<{ memberships: Membership[] }>('/api/v1/auth/login/', { email, password, code })
      // Con un solo restaurante no hay nada que elegir.
      if (memberships.length === 1) return select(memberships[0].membership_id)
      return reload()
    },
    [reload, select],
  )

  const logout = useCallback(async () => {
    try {
      await apiPost('/api/v1/auth/logout/')
    } catch (error) {
      if (!(error instanceof ApiError && (error.status === 401 || error.status === 403))) throw error
    }
    setActiveBranch(null)
    client.clear()
  }, [client])

  return { login, select, logout, reload }
}

/** Clave de traducción para un fallo de las pantallas de acceso. */
export function errorKey(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) return 'auth.errors.throttled'
    if (error.code === 'invalid_credentials') return 'auth.errors.credentials'
    if (error.code === 'mfa_invalid') return 'auth.errors.mfaInvalid'
    if (error.code === 'invalid_invitation') return 'auth.errors.invitation'
    if (error.code === 'membership_unavailable') return 'auth.errors.membership'
  }
  return 'auth.errors.generic'
}
