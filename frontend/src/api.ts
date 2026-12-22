const base = (import.meta.env.VITE_API_BASE || '/api').replace(/\/$/, '')

export function endpoint(path: string) {
  if (!/^\/[a-z0-9/_-]+$/i.test(base) || base.startsWith('//')) {
    throw new Error('Expected a same-origin API path')
  }
  return base + path
}

export async function checkHealth(signal: AbortSignal): Promise<void> {
  const response = await fetch(endpoint('/health'), { signal, cache: 'no-store' })
  if (!response.ok || (await response.json())?.status !== 'ok') {
    throw new Error('Unexpected health response')
  }
}

export class AccountError extends Error {
  constructor(public readonly status: number, message?: string) {
    super(message || 'Check the submitted details and try again.')
  }
}

export function account(path: '/auth/logout', method: 'POST', token: string): Promise<void>
export function account<T>(path: '/genie', method: 'GET' | 'DELETE', token: string, body?: object): Promise<T>
export function account<T>(path: '/auth/register' | '/auth/login' | '/profile' | '/addresses' | `/cart${string}` | `/restaurants${string}` | '/orders/preview', method: 'GET' | 'PUT' | 'POST' | 'DELETE', token?: string, body?: object): Promise<T>
export async function account(path: string, method: string, token?: string, body?: object): Promise<unknown> {
  const response = await fetch(endpoint(path), {
    method, redirect: 'error', credentials: 'omit', cache: 'no-store',
    signal: AbortSignal.timeout(12000),
    headers: {
      ...(token && { Authorization: 'Bearer ' + token }),
      ...(body && { 'Content-Type': 'application/json' }),
    },
    body: body && JSON.stringify(body),
  })
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new AccountError(response.status, data?.message)
  }
  return response.status === 204 ? undefined : response.json()
}
