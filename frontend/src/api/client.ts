// Cliente HTTP mínimo. La sesión viaja en una cookie HttpOnly (P-01); el tenant NUNCA se envía desde aquí.
export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string) {
    super(`HTTP ${status} ${code}`)
    this.status = status
    this.code = code
  }
}

async function parse<T>(response: Response): Promise<T> {
  const text = await response.text()
  let body: unknown = null
  try {
    body = text ? JSON.parse(text) : null
  } catch {
    // respuesta no JSON (p. ej. un error del proxy)
  }
  if (!response.ok) {
    const code = (body as { code?: unknown } | null)?.code
    throw new ApiError(response.status, typeof code === 'string' ? code : '')
  }
  return body as T
}

export async function apiGet<T>(path: string): Promise<T> {
  return parse<T>(await fetch(path, { credentials: 'include', headers: { Accept: 'application/json' } }))
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}

export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  if (!csrfToken()) await fetch('/api/v1/auth/csrf/', { credentials: 'include' })
  return parse<T>(
    await fetch(path, {
      method: 'POST',
      credentials: 'include',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken() },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  )
}

export interface Ready {
  status: 'ready' | 'degraded'
  database: string
  redis: string
}
