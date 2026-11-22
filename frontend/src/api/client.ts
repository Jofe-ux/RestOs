// Cliente HTTP mínimo. La sesión viaja en una cookie HttpOnly (P-01); el tenant NUNCA se envía desde aquí.
export async function apiGet<T>(path: string): Promise<T> {
  const response = await fetch(path, { credentials: 'include', headers: { Accept: 'application/json' } })
  if (!response.ok) throw new Error(`HTTP ${response.status}`)
  return (await response.json()) as T
}

export interface Ready {
  status: 'ready' | 'degraded'
  database: string
  redis: string
}
