import { useQuery } from '@tanstack/react-query'
import { ApiError, apiGet } from '../api/client'
import { url, type Staff } from './api'

export const STAFF_KEY = ['staff']

async function fetchStaff(): Promise<Staff | null> {
  try {
    return await apiGet<Staff>(url('auth/me/'))
  } catch (error) {
    if (error instanceof ApiError && (error.status === 401 || error.status === 403)) return null
    throw error
  }
}

/** Sesión de personal de plataforma: independiente de la de un restaurante. */
export function useStaff(enabled = true) {
  return useQuery({ queryKey: STAFF_KEY, queryFn: fetchStaff, enabled, staleTime: 30_000, retry: 1 })
}
