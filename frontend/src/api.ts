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
  constructor(public readonly status: number, message?: string, public readonly retryAfterMs = 60000, public readonly code?: string) {
    super(message || (status >= 500
      ? 'The service is temporarily unavailable, so this could not be confirmed. Your details are fine. Wait a minute, then try again.'
      : 'Check the submitted details and try again.'))
  }
}

export type LoginResult = { token: string; renewal?: string; expires_in?: number }

// One instance per password login. No storage, cookies, background keepalive or shared users.
export class CustomerSession {
  #access: string
  #grant?: string
  private renewAt: number
  private pending?: Promise<void>
  onExpiry?: () => void
  onRotation?: () => void

  constructor(login: LoginResult) {
    this.#access = login.token
    this.#grant = login.renewal
    this.renewAt = this.deadline(login.expires_in)
  }

  private deadline(seconds?: number) {
    if (!this.#grant || !seconds) return Infinity
    // Leave headroom for a complete 90-second tracking stream and network latency.
    // A clipped final bearer already reaches the hard stop. Do not churn
    // credentials on every request during the last two minutes.
    return Date.now() + (seconds > 120 ? seconds - 120 : seconds) * 1000
  }

  private async renew() {
    const response = await fetch(endpoint('/auth/renew'), {
      method: 'POST', credentials: 'omit', cache: 'no-store', redirect: 'error',
      signal: AbortSignal.timeout(12000),
      headers: { Authorization: 'Session ' + this.#grant },
    })
    if (!response.ok) {
      if (response.status === 401) this.clear()
      throw new AccountError(response.status, undefined, retryAfter(response))
    }
    const next: LoginResult = await response.json()
    // The server consumed this grant. Never retry a spent credential or
    // resurrect a session whose owner signed out while the request was pending.
    if (!this.#grant || !next.token || !next.renewal || next.renewal === this.#grant
        || !Number.isInteger(next.expires_in) || (next.expires_in ?? 0) < 1) {
      this.clear()
      throw new AccountError(401)
    }
    this.#grant = next.renewal
    this.#access = next.token
    this.renewAt = this.deadline(next.expires_in)
    this.onRotation?.()
  }

  async resumeTracking() {
    if (!this.#grant) return false
    this.pending ??= this.renew().finally(() => { this.pending = undefined })
    await this.pending
    return true
  }

  async request(path: string, options: RequestInit) {
    const send = async () => {
      if (this.pending || (this.#grant && Date.now() >= this.renewAt)) {
        await this.resumeTracking()
      }
      if (!this.#access) throw new AccountError(401)
      const headers = new Headers(options.headers)
      headers.set('Authorization', 'Bearer ' + this.#access)
      return heard(await fetch(endpoint(path), { ...options, headers }))
    }
    const previous = this.#access
    const response = await send()
    // A suspended tab or clock skew can leave a read with an expired bearer.
    // Retry reads and revocation only. Never replay a checkout or a Genie turn.
    const canRetry = options.method === 'GET' || path === '/auth/logout'
    if (response.status === 401 && this.#grant && canRetry) {
      if (previous === this.#access) await this.resumeTracking()
      return send()
    }
    return response
  }

  async logout() {
    this.onExpiry = undefined
    try {
      const response = await this.request('/auth/logout', {
        method: 'POST', credentials: 'omit', redirect: 'error', cache: 'no-store',
        signal: AbortSignal.timeout(25000),
      })
      if (!response.ok) throw new AccountError(response.status)
    } finally {
      this.clear()
    }
  }

  clear() {
    this.#access = ''
    this.#grant = undefined
    this.onExpiry?.()
    this.onExpiry = undefined
    this.onRotation = undefined
  }
}

function retryAfter(response: Response): number {
  const header = response.headers.get('Retry-After')
  if (!header) return 60000
  const duration = /^\d+$/.test(header) ? Number(header) * 1000 : Date.parse(header) - Date.now()
  return Number.isFinite(duration) ? Math.min(2147483647, Math.max(1000, duration)) : 60000
}

// Allow Render and the database to wake before sending credentials. Only the
// read-only readiness endpoint is retried. Each probe includes the response body.
let readyAt = 0
/** A check made while the form was being filled in does not need repeating. */
export const recentlyReady = () => Date.now() - readyAt < 180000
export const forgetReady = () => { readyAt = 0 }

export async function waitForReady(onAttempt: (attempt: number, total: number) => void, signal: AbortSignal): Promise<void> {
  const total = 3
  for (let attempt = 1; attempt <= total; attempt++) {
    signal.throwIfAborted()
    onAttempt(attempt, total)
    try {
      const response = await fetch(endpoint('/ready'), {
        signal: AbortSignal.any([signal, AbortSignal.timeout(25000)]),
        cache: 'no-store', redirect: 'error', credentials: 'omit',
      })
      if (!response.ok) throw new AccountError(response.status, undefined, retryAfter(response))
      if ((await response.json())?.status !== 'ready') throw new AccountError(503)
      readyAt = Date.now()
      return
    } catch (error) {
      signal.throwIfAborted()
      if (attempt === total || (error instanceof AccountError && ![408, 500, 502, 503, 504].includes(error.status))) {
        throw error
      }
      await new Promise<void>(resolve => setTimeout(resolve, attempt * 2000))
    }
  }
}

// The free server sleeps after 15 quiet minutes. A request sent then can time out on its way, and
// a checkout or a session renewal must never be sent twice. So wait for the read-only readiness
// check first, and only then send the request once.
const QUIET_MS = 10 * 60000
let wake: Promise<void> | undefined
let wakingNow = false
const watchers = new Set<() => void>()
function announce(value: boolean) { wakingNow = value; watchers.forEach(watcher => watcher()) }
export const serverWaking = {
  subscribe: (watcher: () => void) => { watchers.add(watcher); return () => { watchers.delete(watcher) } },
  current: () => wakingNow,
}
/** Any answer, even a refusal, proves that the server is up. */
function heard(response: Response) {
  if (readyAt && response.status < 500) readyAt = Math.max(readyAt, Date.now())
  return response
}

export function awake(): Promise<void> {
  if (!readyAt || Date.now() - readyAt < QUIET_MS) return Promise.resolve()
  wake ??= (async () => {
    // An awake server answers at once, so the message appears only when there is a real wait.
    const timer = window.setTimeout(() => announce(true), 1200)
    // After a failed check the request is still tried, and reports its own error.
    try { await waitForReady(() => undefined, new AbortController().signal) } catch { /* reported by the request */ }
    finally { window.clearTimeout(timer); announce(false); wake = undefined }
  })()
  return wake
}

/** No answer, or an answer from a server that is still waking. Refusals are never resent. */
export const interrupted = (error: unknown) => error instanceof AccountError
  ? [408, 502, 503, 504].includes(error.status) : error instanceof Error && error.name !== 'AbortError'

/**
 * Sends a request that is safe to repeat. After an interruption it waits until the server is
 * ready and sends the same request again, so a sleeping server costs time and never a click.
 */
export async function dependable<T>(send: () => Promise<T>, waiting: () => void, signal = new AbortController().signal): Promise<T> {
  for (let attempt = 1; ; attempt++) {
    try {
      return await send()
    } catch (error) {
      if (attempt === 3 || signal.aborted || !interrupted(error)) throw error
      waiting()
      await waitForReady(waiting, signal)
    }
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
  /** False for an address saved before coverage was checked during setup. */
  deliverable?: boolean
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
  additional_fees_paise?: number
  constraints?: {
    max_total_paise: number | null
    diet?: string
    allergens?: string[]
    unresolved?: string[]
    max_eta_minutes?: number | null
  }
  blockers: string[]
  eta: Estimate | null
  lines: { dish: Dish; quantity: number; unit_paise: number; subtotal_paise: number; blockers: string[] }[]
}

export type Preview = {
  confirmation_id: string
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
  /** Stage deadlines from the server. Separate from the real-world estimate in the cart. */
  simulation?: { server_time: string; due: Record<string, string> }
}

// Learned from order replies. A monotonic base keeps countdowns right when a device clock is wrong.
let serverOffset: number | null = null

/** Slow delivery only makes a reading look older, so the latest implied time is the best one. */
export function syncServerClock(order: Pick<OrderReceipt, 'simulation'>) {
  const offset = Date.parse(order.simulation?.server_time ?? '') - performance.now()
  if (Number.isFinite(offset)) serverOffset = Math.max(serverOffset ?? -Infinity, offset)
}

export const serverNow = () => serverOffset === null ? Date.now() : performance.now() + serverOffset

export type CheckoutResult =
  | { status: 'placed'; receipt: OrderReceipt }
  | { status: 'second_approval_required'; second_challenge: string }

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

/** An amount ending in .99 is how the server keeps "under ₹150". */
export const formatLimit = (paise: number) =>
  paise % 100 === 99 ? `under ${formatRupees(paise + 1)}` : `up to ${formatRupees(paise)}`

export const formatEta = (value?: Estimate | null) =>
  value?.total_minutes == null
    ? value?.destination_type === 'outside_catalog_coverage'
      ? 'Outside the delivery area'
      : 'Add an address for delivery time'
    : `About ${value.total_minutes} min (estimate)`

const DIETS: Record<string, string> = { veg: 'Vegetarian', jain: 'Jain', eggetarian: 'Eggetarian', nonveg: 'Non-vegetarian' }
export const dietName = (diet: string) => DIETS[diet] ?? diet

export function account<T>(path: '/genie', method: 'GET' | 'DELETE', token: CustomerSession, body?: object): Promise<T>
export function account<T>(path: '/genie/cart-switch', method: 'POST', token: CustomerSession, body: object): Promise<T>
export function account<T>(path: '/genie/cloudflare-consent', method: 'PUT' | 'DELETE', token: CustomerSession, body?: object): Promise<T>
export function account<T>(
  path:
    | '/allergens'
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
  token?: CustomerSession,
  body?: object,
  signal?: AbortSignal,
): Promise<T>
export async function account(path: string, method: string, token?: CustomerSession, body?: object, signal?: AbortSignal): Promise<unknown> {
  const timeout = path === '/auth/login' || path === '/auth/register' ? 30000
    : path === '/profile' && method === 'GET' ? 25000 : 12000
  if (token) await awake()
  const timeoutSignal = AbortSignal.timeout(timeout)
  const options: RequestInit = {
    method, redirect: 'error', credentials: 'omit', cache: 'no-store',
    signal: signal ? AbortSignal.any([signal, timeoutSignal]) : timeoutSignal,
    headers: {
      ...(path === '/auth/login' && { 'X-Session-Continuity': '1' }),
      ...(body && { 'Content-Type': 'application/json' }),
    },
    body: body && JSON.stringify(body),
  }
  const response = token ? await token.request(path, options) : await fetch(endpoint(path), options)
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw new AccountError(response.status, data?.message, retryAfter(response), data?.error)
  }
  return response.status === 204 ? undefined : response.json()
}
