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

export type Profile = {
  city: string
  diet: string
  budget: number | null
  allergens: string[]
  known_allergens?: string[]
  unknown_allergens: string[]
  version: number
}

export type Address = {
  id: string
  revision: number
  city: string
  source: string
  address_text: string | null
  lat: number | null
  lng: number | null
  is_default: boolean
  coordinates_verified: boolean
}

export type Dish = {
  id: string
  name: string
  price: number
  allergens: string[] | null
  veg_type: string
  jain_friendly: boolean
  spice_level: number
  rating?: number
  prep_minutes?: number
}

export type Restaurant = {
  id: string
  name: string
  city?: string
  cuisine: string
  rating: number
  open_hours?: string
  is_open?: boolean
  price_band?: number
}

export type Estimate = {
  prep_minutes?: number
  travel_minutes?: number | null
  total_minutes: number | null
  destination_type?: string
}

export type Match = {
  restaurant: Restaurant
  dish: Dish
  eta: Estimate
  orderable: boolean
}

export type Page = {
  matches: Match[]
  next_offset: number | null
  restaurant: Restaurant | null
}

export type Cart = {
  version: number
  cart_id: string
  restaurant: Restaurant | null
  total_paise: number
  blockers: string[]
  eta: Estimate | null
  lines: { dish: Dish; quantity: number; unit_paise: number; subtotal_paise: number; blockers: string[] }[]
}

export type Preview = {
  cart: Cart
  expires_at: string
  approvals_required: number
  destination: { city: string; source: string; address_text: string | null }
}

export type OrderEvent = {
  status: string
  occurred_at: string
}

export type OrderReceipt = {
  order_id: string
  placed_at: string
  status: string
  events: OrderEvent[]
  cart: Cart
  destination: { city: string; source: string; address_text: string | null }
  simulated?: boolean
}

export type TraceEntry = {
  name: string
  outcome: string
  ms: number
  label?: string
  running?: boolean
  seq?: number
  elapsed_ms?: number
  started_ms?: number
  request_id?: string
  at?: string
}

export const formatRupees = (paise: number) =>
  '₹' + (paise / 100).toLocaleString('en-IN')

export const formatEta = (value?: Estimate | null) =>
  value?.total_minutes == null
    ? 'ETA unavailable'
    : `Estimated ${value.total_minutes} min · simulated`

export function account(path: '/auth/logout', method: 'POST', token: string): Promise<void>
export function account<T>(path: '/genie', method: 'GET' | 'DELETE', token: string, body?: object): Promise<T>
export function account<T>(path: '/genie/cloudflare-consent', method: 'PUT' | 'DELETE', token: string, body?: object): Promise<T>
export function account<T>(
  path:
    | '/auth/register'
    | '/auth/login'
    | '/profile'
    | '/addresses'
    | `/addresses/${string}`
    | `/cart${string}`
    | `/restaurants${string}`
    | `/groups${string}`
    | `/recommendations${string}`
    | '/orders/preview'
    | '/orders'
    | `/orders${string}`,
  method: 'GET' | 'PUT' | 'POST' | 'DELETE',
  token?: string,
  body?: object,
): Promise<T>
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
