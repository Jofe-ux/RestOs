// Cliente HTTP mínimo. La sesión viaja en una cookie HttpOnly (P-01); el tenant NUNCA se envía desde aquí.
export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly retryAfter: number | null
  /** Mensaje en español que envía el servidor, si lo hay. */
  readonly detail: string

  constructor(status: number, code: string, retryAfter: number | null = null, detail = '') {
    super(`HTTP ${status} ${code}`)
    this.status = status
    this.code = code
    this.retryAfter = retryAfter
    this.detail = detail
  }
}

/** Errores de validación de DRF ({campo: [mensajes]}) en una sola línea. */
function fieldErrors(body: Record<string, unknown>): string {
  return Object.entries(body)
    .filter(([, value]) => Array.isArray(value))
    .map(([field, value]) => `${field}: ${(value as unknown[]).join(' ')}`)
    .join(' · ')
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
    const data = (body ?? {}) as Record<string, unknown>
    const { code, retry_after: retry, message } = data
    throw new ApiError(
      response.status,
      typeof code === 'string' ? code : '',
      typeof retry === 'number' ? retry : null,
      typeof message === 'string' ? message : fieldErrors(data),
    )
  }
  return body as T
}

let activeBranch: string | null = null

/** Sucursal que acompaña las peticiones del restaurante. El servidor la valida; nunca decide el tenant. */
export function setActiveBranch(branch: string | null) {
  activeBranch = branch
}

function branchHeader(path: string): Record<string, string> {
  const scoped = path.startsWith('/api/v1/') && !/^\/api\/v1\/(auth|platform|terminal|health)\//.test(path)
  return scoped && activeBranch ? { 'X-Branch-Id': activeBranch } : {}
}

export async function apiGet<T>(path: string): Promise<T> {
  const headers = { Accept: 'application/json', ...branchHeader(path) }
  return parse<T>(await fetch(path, { credentials: 'include', headers }))
}

function csrfToken(): string {
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/)
  return match ? decodeURIComponent(match[1]) : ''
}

export async function apiSend<T>(
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body?: unknown,
  extra: Record<string, string> = {},
): Promise<T> {
  if (!csrfToken()) await fetch('/api/v1/auth/csrf/', { credentials: 'include' })
  return parse<T>(
    await fetch(path, {
      method,
      credentials: 'include',
      headers: {
        Accept: 'application/json',
        'Content-Type': 'application/json',
        'X-CSRFToken': csrfToken(),
        ...branchHeader(path),
        ...extra,
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  )
}

export function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return apiSend<T>('POST', path, body)
}

export interface Ready {
  status: 'ready' | 'degraded'
  database: string
  redis: string
}
