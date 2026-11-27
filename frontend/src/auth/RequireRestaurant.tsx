import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { SessionPending } from './SessionPending'
import { useSession } from './session'

/** Guarda de navegación: solo comodidad. La autorización real la hace el servidor en cada petición. */
export function RequireRestaurant({ children }: { children: ReactNode }) {
  const session = useSession()
  if (!session.data) return <SessionPending failed={session.isError} retry={() => void session.refetch()} />
  if (!session.data.authenticated) return <Navigate to="/ingresar" replace />
  if (!session.data.current) return <Navigate to="/ingresar/restaurante" replace />
  return <>{children}</>
}
