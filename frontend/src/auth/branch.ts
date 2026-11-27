import { useSyncExternalStore } from 'react'

// Sucursal activa por membresía. Es una comodidad de este navegador: el servidor la valida en cada petición.
const chosen = new Map<string, string | null>()
const listeners = new Set<() => void>()
const key = (membership: string) => `restoos.branch.${membership}`

export function storedBranch(membership: string): string | null {
  if (!chosen.has(membership)) {
    let saved: string | null = null
    try {
      saved = localStorage.getItem(key(membership))
    } catch {
      // almacenamiento bloqueado: se elige de nuevo en cada visita
    }
    chosen.set(membership, saved)
  }
  return chosen.get(membership) ?? null
}

export function chooseBranch(membership: string, branch: string | null) {
  chosen.set(membership, branch)
  try {
    if (branch) localStorage.setItem(key(membership), branch)
    else localStorage.removeItem(key(membership))
  } catch {
    // ver arriba
  }
  listeners.forEach((listener) => listener())
}

export function forgetBranches() {
  chosen.clear()
}

export function useActiveBranch(membership: string | undefined): string | null {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener)
      return () => listeners.delete(listener)
    },
    () => (membership ? storedBranch(membership) : null),
  )
}
