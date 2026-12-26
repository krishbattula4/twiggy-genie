import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  ChefHat,
  Clock,
  MapPin,
  PackageCheck,
  Radio,
  RefreshCw,
  RotateCcw,
  Search,
  Truck,
} from 'lucide-react'
import {
  account,
  awake,
  type CustomerSession,
  AccountError,
  formatRupees,
  serverNow,
  syncServerClock,
  type Cart,
  type OrderReceipt,
  type Page,
} from '../api'
import { CartSwitchDialog } from './CartSwitchDialog'
import { placeName } from './DeliveryPlace'
import { FoodPhoto } from './FoodPhoto'
import { OrderCelebration, OrderProgress, type Celebration } from './OrderProgress'
import { OrdersSkeleton } from './Skeletons'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const
const TERMINAL = new Set(['DELIVERED', 'CANCELLED'])
const PAGE_SIZE = 20

export const STEP_LABELS: Record<string, string> = {
  PLACED: 'Placed',
  ACCEPTED: 'Accepted',
  PREPARING: 'Preparing',
  OUT_FOR_DELIVERY: 'Out for delivery',
  DELIVERED: 'Delivered',
  CANCELLED: 'Cancelled',
}

function StepIcon({ status }: { status: string }) {
  if (status === 'ACCEPTED') return <CheckCircle2 aria-hidden size={15} />
  if (status === 'PREPARING') return <ChefHat aria-hidden size={15} />
  if (status === 'OUT_FOR_DELIVERY') return <Truck aria-hidden size={15} />
  if (status === 'DELIVERED') return <PackageCheck aria-hidden size={15} />
  if (status === 'CANCELLED') return <Ban aria-hidden size={15} />
  return <Clock aria-hidden size={15} />
}

function formatOrderWhen(iso: string) {
  const date = new Date(iso)
  if (!Number.isFinite(date.getTime())) return '—'
  const today = new Date()
  const sameDay =
    date.getFullYear() === today.getFullYear() &&
    date.getMonth() === today.getMonth() &&
    date.getDate() === today.getDate()
  const time = date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  if (sameDay) return time
  const day = date.toLocaleDateString('en-IN', { day: 'numeric', month: 'short' })
  return `${day}, ${time}`
}

type StatusFilter = 'all' | 'active' | 'delivered' | 'cancelled'
type StreamState = 'idle' | 'connecting' | 'live' | 'reconnecting' | 'waiting' | 'ended' | 'error'

// Automatic recovery is bounded. A stream that stays up this long clears earlier failures.
const DROP_RETRIES = 8
const BUSY_RETRIES = 12
const STABLE_MS = 10_000
// The server sends a keepalive every 15 seconds. Longer silence means a dead connection.
const SILENT_MS = 40_000

/** Retry-After as milliseconds. Dates and seconds are both valid. Capped to survive bad clocks. */
function retryDelay(header: string | null) {
  const wait = header && /^\d+$/.test(header) ? Number(header) * 1000 : Date.parse(header ?? '') - Date.now()
  return Number.isFinite(wait) ? Math.min(300_000, Math.max(1000, wait)) : 60_000
}
export type TrackingStatus = { orderId?: string; state: StreamState; error: string }

type PendingReorder = {
  cart: Cart
  restaurantId: string
  restaurantName: string
  items: { dish_id: string; name: string; quantity: number }[]
  skipped: { name: string; reason: string }[]
}

export function OrderTracker({
  token,
  cart,
  activeOrderId,
  refreshKey,
  hidden = false,
  followInChat = false,
  onOrdersLoaded,
  onTrackingChange,
  onSelectOrder,
  onCancelled,
  onCartReplaced,
  onOpenCart,
  onRefreshCart,
  onGoToChat,
  onBrowse,
  onViewOrder,
  headerControls,
}: {
  token: CustomerSession
  cart?: Cart
  activeOrderId?: string
  refreshKey: number
  hidden?: boolean
  followInChat?: boolean
  onOrdersLoaded?: (orders: OrderReceipt[]) => void
  onTrackingChange?: (value: TrackingStatus) => void
  onSelectOrder?: (orderId: string) => void
  onCancelled?: (receipt: OrderReceipt) => void
  onCartReplaced?: (cart: Cart) => void
  onOpenCart?: () => void
  onRefreshCart?: () => void
  onGoToChat?: () => void
  onBrowse?: () => void
  onViewOrder?: (orderId: string) => void
  headerControls?: ReactNode
}) {
  const [orders, setOrders] = useState<OrderReceipt[]>([])
  const [hasMore, setHasMore] = useState(false)
  const [loadingMore, setLoadingMore] = useState(false)
  const [selectedId, setSelectedId] = useState<string | undefined>(activeOrderId)
  const [tracked, setTracked] = useState<OrderReceipt | undefined>()
  const [streamState, setStreamState] = useState<StreamState>('idle')
  const [loading, setLoading] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [reordering, setReordering] = useState(false)
  const [reorderNotice, setReorderNotice] = useState<{ kind: 'ok' | 'warn'; text: string } | null>(null)
  const [pendingReorder, setPendingReorder] = useState<PendingReorder | null>(null)
  const [searchText, setSearchText] = useState('')
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all')
  const [error, setError] = useState('')
  const [reloadTick, setReloadTick] = useState(0)
  const [visible, setVisible] = useState(document.visibilityState === 'visible')
  const [now, setNow] = useState(serverNow)
  const [celebration, setCelebration] = useState<Celebration | null>(null)
  const celebrated = useRef(0)

  const shouldTrack = visible && (!hidden || followInChat)
  const onOrdersLoadedRef = useRef(onOrdersLoaded)
  onOrdersLoadedRef.current = onOrdersLoaded
  const streamAbortRef = useRef<AbortController | null>(null)
  const loadGeneration = useRef(0)
  // Monotonic. Shared by every order here because the limit belongs to the account.
  const busyUntil = useRef(0)
  // Random per tracker. The server may replace only this tracker's own stale stream.
  const connectionId = useRef(crypto.randomUUID())
  const activeOrderRef = useRef(activeOrderId)
  activeOrderRef.current = activeOrderId
  const seenStatusesRef = useRef<Map<string, string> | null>(null)
  const celebratedRef = useRef<Set<string>>(new Set())
  const detailRef = useRef<HTMLDivElement>(null)

  const triggerCelebration = useCallback((order: OrderReceipt, kind: 'placed' | 'delivered') => {
    const key = `${order.order_id}:${kind}`
    if (celebratedRef.current.has(key)) return
    celebratedRef.current.add(key)
    setCelebration({
      orderId: order.order_id,
      kind,
      restaurant: order.cart.restaurant?.name ?? 'your restaurant',
      at: Date.now(),
    })
  }, [])

  const inspectTransitions = useCallback((list: OrderReceipt[]) => {
    list.forEach(syncServerClock)
    if (seenStatusesRef.current === null) {
      const seed = new Map<string, string>()
      for (const order of list) seed.set(order.order_id, order.status)
      seenStatusesRef.current = seed
      return
    }
    const seen = seenStatusesRef.current
    for (const order of list) {
      const prev = seen.get(order.order_id)
      seen.set(order.order_id, order.status)
      if (!prev && order.status === 'PLACED') {
        triggerCelebration(order, 'placed')
      } else if (prev && prev !== 'DELIVERED' && order.status === 'DELIVERED') {
        triggerCelebration(order, 'delivered')
      }
    }
  }, [triggerCelebration])

  useEffect(() => {
    if (!celebration) return
    // Seen on this page once, so it does not follow the customer to the next one.
    if (!hidden) celebrated.current = celebration.at
    else if (celebrated.current === celebration.at) { setCelebration(null); return }
    const timer = window.setTimeout(() => {
      setCelebration(current => (current?.at === celebration.at ? null : current))
    }, hidden && celebration.kind === 'placed' ? 4000 : 8000) // The chat already shows a new order.
    return () => window.clearTimeout(timer)
  }, [celebration, hidden])

  useEffect(() => { onOrdersLoadedRef.current?.(orders) }, [orders])
  useEffect(() => {
    function visibilityChanged() { setVisible(document.visibilityState === 'visible') }
    document.addEventListener('visibilitychange', visibilityChanged)
    return () => document.removeEventListener('visibilitychange', visibilityChanged)
  }, [])
  useEffect(() => {
    onTrackingChange?.({ orderId: selectedId, state: streamState, error })
  }, [selectedId, streamState, error, onTrackingChange])

  useEffect(() => {
    if (activeOrderId) setSelectedId(activeOrderId)
  }, [activeOrderId])

  useEffect(() => {
    setReorderNotice(null)
  }, [selectedId])

  const loadOrders = useCallback(async () => {
    const generation = ++loadGeneration.current
    setLoading(true)
    setError('')
    try {
      const list = await account<OrderReceipt[]>(`/orders?limit=${PAGE_SIZE}&offset=0`, 'GET', token)
      if (generation !== loadGeneration.current) return
      inspectTransitions(list)
      setHasMore(list.length === PAGE_SIZE)
      setOrders(previous => {
        const freshIds = new Set(list.map(item => item.order_id))
        const merged = list.map(item => {
          const latest = previous.find(known => known.order_id === item.order_id)
          return latest && latest.events.length > item.events.length ? latest : item
        })
        const older = previous.filter(item => !freshIds.has(item.order_id))
        const combined = [...merged, ...older]
        const selected = previous.find(item => item.order_id === activeOrderRef.current)
        if (selected && !combined.some(item => item.order_id === selected.order_id)) combined.unshift(selected)
        return combined
      })
      setSelectedId(current => {
        if (activeOrderRef.current) return activeOrderRef.current
        if (current && list.some(item => item.order_id === current)) return current
        return list[0]?.order_id
      })
    } catch (err) {
      if (generation !== loadGeneration.current) return
      setError(err instanceof AccountError && err.status === 401
        ? 'Sign in again to view orders.'
        : 'Unable to load order history.')
    } finally {
      if (generation === loadGeneration.current) setLoading(false)
    }
  }, [token, inspectTransitions])

  // Only the selected order streams. Read the others once when their next stage is due.
  useEffect(() => {
    if (!shouldTrack) return
    const next = Math.min(...orders
      .filter(item => item.order_id !== selectedId && !TERMINAL.has(item.status) && item.simulation)
      .map(item => Date.parse(item.simulation!.due[STEPS[STEPS.indexOf(item.status as (typeof STEPS)[number]) + 1]])))
    if (!Number.isFinite(next)) return
    let cancelled = false
    let timer: number
    async function refreshOthers() {
      try {
        const list = await account<OrderReceipt[]>(`/orders?limit=${PAGE_SIZE}&offset=0`, 'GET', token)
        if (cancelled) return
        inspectTransitions(list)
        setOrders(previous => previous.map(item => {
          const fresh = list.find(known => known.order_id === item.order_id)
          return fresh && fresh.events.length > item.events.length ? fresh : item
        }))
      } catch {
        if (!cancelled) timer = window.setTimeout(() => { void refreshOthers() }, 15_000)
      }
    }
    timer = window.setTimeout(() => { void refreshOthers() }, Math.max(2000, next - serverNow() + 500))
    return () => { cancelled = true; window.clearTimeout(timer) }
  }, [orders, selectedId, shouldTrack, token, inspectTransitions])

  async function loadMoreOrders() {
    if (loadingMore || !hasMore) return
    setLoadingMore(true)
    setError('')
    try {
      const page = await account<OrderReceipt[]>(
        `/orders?limit=${PAGE_SIZE}&offset=${orders.length}`,
        'GET',
        token,
      )
      setHasMore(page.length === PAGE_SIZE)
      setOrders(previous => {
        const known = new Set(previous.map(item => item.order_id))
        const next = page.filter(item => !known.has(item.order_id))
        const seen = seenStatusesRef.current
        if (seen) {
          for (const item of next) seen.set(item.order_id, item.status)
        }
        return [...previous, ...next]
      })
    } catch {
      setError('Unable to load older orders.')
    } finally {
      setLoadingMore(false)
    }
  }

  useEffect(() => {
    void loadOrders()
    return () => { loadGeneration.current++ }
  }, [loadOrders, refreshKey, reloadTick, shouldTrack])

  useEffect(() => {
    if (!selectedId || !shouldTrack) {
      setStreamState('idle')
      return
    }
    let cancelled = false
    let drops = 0
    let refusals = 0
    let rotating = false
    let resumedAfterExpiry = false
    let reconnectTimer: number | undefined
    let controller: AbortController | null = null

    function schedule(delay: number) {
      window.clearTimeout(reconnectTimer)
      reconnectTimer = window.setTimeout(() => { void connect() }, delay)
    }

    function applyReceipt(receipt: OrderReceipt) {
      inspectTransitions([receipt])
      setTracked(previous => previous?.order_id === receipt.order_id && previous.events.length > receipt.events.length ? previous : receipt)
      setOrders(prev => prev.some(item => item.order_id === receipt.order_id)
        ? prev.map(item => item.order_id === receipt.order_id && item.events.length <= receipt.events.length ? receipt : item)
        : [receipt, ...prev])
    }

    /** The server refused a stream. Wait as told, then read the order once before asking again. */
    function waitForSlot(delay: number) {
      refusals += 1
      if (refusals > BUSY_RETRIES) {
        // A manual Refresh must still respect the last wait the server asked for.
        busyUntil.current = performance.now() + delay
        setStreamState('error')
        setError('Live tracking is still busy. Your order is unaffected. Refresh to try again.')
        return
      }
      // Retry-After is the minimum. Repeated refusals back off further, slightly apart per tab.
      const pause = Math.max(delay, Math.min(60_000, 1000 * 2 ** refusals)) + Math.random() * 500
      busyUntil.current = performance.now() + pause
      setStreamState('waiting')
      window.clearTimeout(reconnectTimer)
      reconnectTimer = window.setTimeout(() => { busyUntil.current = 0; void catchUp() }, pause)
    }

    async function catchUp() {
      try {
        const receipt = await account<OrderReceipt>(`/orders/${encodeURIComponent(selectedId!)}`, 'GET', token)
        if (cancelled) return
        applyReceipt(receipt)
        if (TERMINAL.has(receipt.status)) {
          setStreamState('ended')
          return
        }
      } catch { /* The stream reports its own failure. */ }
      void connect()
    }

    async function connect() {
      if (cancelled || !selectedId) return
      const held = busyUntil.current - performance.now()
      if (held > 0) {
        setStreamState('waiting')
        window.clearTimeout(reconnectTimer)
        reconnectTimer = window.setTimeout(() => { busyUntil.current = 0; void catchUp() }, held)
        return
      }
      controller?.abort()
      const own = controller = new AbortController()
      let stableTimer: number | undefined
      let silentTimer: number | undefined
      streamAbortRef.current = own
      // A planned 90-second rotation is not an interruption worth announcing.
      if (!rotating) setStreamState(drops === 0 ? 'connecting' : 'reconnecting')
      rotating = false
      try {
        await awake()
        const response = await token.request(`/orders/${encodeURIComponent(selectedId)}/stream`, {
          method: 'GET',
          cache: 'no-store',
          credentials: 'omit',
          redirect: 'error',
          headers: {
            Accept: 'text/event-stream',
            'X-Tracking-Connection': connectionId.current,
          },
          signal: AbortSignal.any([own.signal, AbortSignal.timeout(100000)]),
        })
        if (response.status === 401) {
          if (!cancelled) {
            setStreamState('error')
            setError('Session expired. Sign in again to resume live tracking.')
          }
          return
        }
        if (response.status === 404) {
          if (!cancelled) {
            setStreamState('error')
            setError('Order not found for this account.')
          }
          return
        }
        if (response.status === 429) {
          if (!cancelled) waitForSlot(retryDelay(response.headers.get('Retry-After')))
          return
        }
        if (!response.ok || !response.body) {
          throw new Error('stream_unavailable')
        }
        if (!cancelled) {
          setStreamState('live')
          setError('')
        }
        const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
        stableTimer = window.setTimeout(() => { drops = 0; refusals = 0 }, STABLE_MS)
        let buffer = ''
        let currentEvent = ''
        let finished = false
        while (!cancelled) {
          window.clearTimeout(silentTimer)
          silentTimer = window.setTimeout(() => { void reader.cancel().catch(() => undefined) }, SILENT_MS)
          const chunk = await reader.read()
          window.clearTimeout(silentTimer)
          if (chunk.done) break
          buffer += chunk.value
          const lines = buffer.split('\n')
          buffer = lines.pop() ?? ''
          for (const rawLine of lines) {
            const line = rawLine.trimEnd()
            if (line.startsWith('event:')) {
              currentEvent = line.slice(6).trim()
            } else if (line.startsWith('data:')) {
              const jsonText = line.slice(5).trim()
              if (!jsonText) continue
              const payload = JSON.parse(jsonText) as OrderReceipt & { code?: string; message?: string; status?: string }
              if (cancelled) return
              if (currentEvent === 'order_status' && payload.order_id === selectedId) {
                resumedAfterExpiry = false
                applyReceipt(payload)
                if (TERMINAL.has(payload.status)) {
                  finished = true
                }
              } else if (currentEvent === 'tracking_complete') {
                finished = true
                setStreamState('ended')
              } else if (currentEvent === 'reconnect') {
                drops = 0
                refusals = 0
                rotating = true
                own.abort()
                schedule(500)
                return
              } else if (currentEvent === 'error') {
                // A tab suspended mid-stream can resume after the server has closed
                // that bearer. Reauthorize once and reconnect to the same order.
                if (payload.code === 'authentication_required' && !resumedAfterExpiry) {
                  resumedAfterExpiry = true
                  if (await token.resumeTracking()) {
                    if (cancelled) return
                    own.abort()
                    schedule(500)
                    return
                  }
                }
                setError(payload.message || 'Live tracking stopped.')
                setStreamState('error')
                finished = true
                return
              }
              currentEvent = ''
            }
          }
        }
        if (!cancelled) {
          if (finished) {
            setStreamState('ended')
          } else {
            throw new Error('stream_closed')
          }
        }
      } catch (failure) {
        if (cancelled || own.signal.aborted) return
        own.abort()
        if (failure instanceof AccountError && failure.status === 401) {
          setStreamState('error')
          setError('Session expired. Sign in again to resume live tracking.')
          return
        }
        if (failure instanceof AccountError && failure.status === 429) {
          waitForSlot(failure.retryAfterMs)
          return
        }
        if (drops >= DROP_RETRIES) {
          setStreamState('error')
          setError('Live updates stopped. Choose Refresh to reconnect.')
          return
        }
        drops += 1
        setStreamState('reconnecting')
        schedule(Math.min(30_000, 1000 * 2 ** (drops - 1)))
      } finally {
        window.clearTimeout(stableTimer)
        window.clearTimeout(silentTimer)
      }
    }

    // Back online: skip the remaining backoff, but never a wait the server asked for.
    function online() {
      if (busyUntil.current > performance.now() || drops === 0) return
      drops = 0
      schedule(0)
    }

    window.addEventListener('online', online)
    void connect()
    return () => {
      cancelled = true
      window.removeEventListener('online', online)
      window.clearTimeout(reconnectTimer)
      controller?.abort()
      if (streamAbortRef.current === controller) streamAbortRef.current = null
    }
  }, [selectedId, token, reloadTick, refreshKey, shouldTrack, inspectTransitions])

  async function cancelOrder(orderId: string) {
    setCancelling(true)
    setError('')
    streamAbortRef.current?.abort()
    try {
      const updated = await account<OrderReceipt>(`/orders/${encodeURIComponent(orderId)}/cancel`, 'POST', token)
      seenStatusesRef.current?.set(updated.order_id, updated.status)
      setTracked(updated)
      setOrders(prev => prev.map(item => (item.order_id === updated.order_id ? updated : item)))
      onCancelled?.(updated)
      setStreamState('ended')
    } catch (err) {
      setError(err instanceof AccountError ? err.message : 'Unable to cancel this order.')
    } finally {
      setCancelling(false)
      setReloadTick(n => n + 1)
    }
  }

  async function commitReorder(
    snapshot: Cart,
    restaurantId: string,
    items: { dish_id: string; name: string; quantity: number }[],
    mode: 'add' | 'replace',
    skipped: { name: string; reason: string }[],
    restaurantName: string,
  ) {
    const next = await account<Cart>('/cart/reorder', 'POST', token, {
      cart_id: snapshot.cart_id,
      expected_version: snapshot.version,
      restaurant_id: restaurantId,
      items: items.map(entry => ({ dish_id: entry.dish_id, quantity: entry.quantity })),
      mode,
      idempotency_key: crypto.randomUUID(),
    })
    onCartReplaced?.(next)
    setPendingReorder(null)
    const addedCount = items.reduce((sum, entry) => sum + entry.quantity, 0)
    const skippedNote = skipped.length
      ? ` Skipped ${skipped.map(s => `${s.name} (${s.reason})`).join(', ')}.`
      : ''
    setReorderNotice({
      kind: skipped.length ? 'warn' : 'ok',
      text: `${mode === 'replace' ? 'Replaced cart with' : 'Added'} ${addedCount} ${addedCount === 1 ? 'item' : 'items'} from ${restaurantName}.${skippedNote}`,
    })
  }

  async function startReorder(order: OrderReceipt) {
    const rest = order.cart.restaurant
    if (!rest || !order.cart.lines.length || reordering) return
    setReordering(true)
    setReorderNotice(null)
    setError('')
    try {
      const freshCart = await account<Cart>('/cart', 'GET', token)
      const needed = new Set(order.cart.lines.map(line => line.dish.id))
      let offset = 0
      let menuPage: Page | undefined
      for (let i = 0; i < 5; i++) {
        const fetched = await account<Page>(
          `/restaurants/${encodeURIComponent(rest.id)}/menu?limit=50${offset ? `&offset=${offset}` : ''}`,
          'GET',
          token,
        )
        if (!menuPage) menuPage = { ...fetched, matches: [...fetched.matches] }
        else menuPage.matches.push(...fetched.matches)
        const foundAll = [...needed].every(id => menuPage!.matches.some(m => m.dish.id === id))
        if (foundAll || fetched.next_offset == null) break
        offset = fetched.next_offset
      }
      if (!menuPage?.restaurant || menuPage.restaurant.is_open === false) {
        setReorderNotice({ kind: 'warn', text: `${rest.name} is currently closed or unavailable.` })
        return
      }
      const available: { dish_id: string; name: string; quantity: number }[] = []
      const skipped: { name: string; reason: string }[] = []
      for (const line of order.cart.lines) {
        const match = menuPage.matches.find(item => item.dish.id === line.dish.id)
        if (!match) {
          skipped.push({ name: line.dish.name, reason: 'unavailable under current filters' })
        } else if (!match.orderable) {
          skipped.push({ name: line.dish.name, reason: 'blocked by current constraints' })
        } else {
          available.push({ dish_id: match.dish.id, name: match.dish.name, quantity: line.quantity })
        }
      }
      if (!available.length) {
        setReorderNotice({
          kind: 'warn',
          text: `None of the dishes from ${rest.name} can be reordered right now (${skipped.map(s => `${s.name}: ${s.reason}`).join('; ')}).`,
        })
        return
      }
      const switching = Boolean(freshCart.restaurant && freshCart.lines.length && freshCart.restaurant.id !== rest.id)
      if (switching) {
        setPendingReorder({
          cart: freshCart,
          restaurantId: rest.id,
          restaurantName: menuPage.restaurant.name,
          items: available,
          skipped,
        })
        return
      }
      const mode: 'add' | 'replace' = freshCart.lines.length ? 'add' : 'replace'
      await commitReorder(freshCart, rest.id, available, mode, skipped, menuPage.restaurant.name)
    } catch (err) {
      if (err instanceof AccountError && err.status === 409) {
        onRefreshCart?.()
        setReorderNotice({ kind: 'warn', text: `${err.message} Refreshing your cart.` })
      } else {
        setReorderNotice({
          kind: 'warn',
          text: err instanceof AccountError ? err.message : 'We couldn’t check this order against today’s menu. Try again in a moment.',
        })
      }
    } finally {
      setReordering(false)
    }
  }

  const filterCounts = useMemo(() => {
    let active = 0
    let delivered = 0
    let cancelled = 0
    for (const order of orders) {
      if (order.status === 'DELIVERED') delivered++
      else if (order.status === 'CANCELLED') cancelled++
      else active++
    }
    return { all: orders.length, active, delivered, cancelled }
  }, [orders])

  const filteredOrders = useMemo(() => {
    const q = searchText.trim().toLowerCase()
    return orders.filter(order => {
      if (statusFilter === 'active' && TERMINAL.has(order.status)) return false
      if (statusFilter === 'delivered' && order.status !== 'DELIVERED') return false
      if (statusFilter === 'cancelled' && order.status !== 'CANCELLED') return false
      if (!q) return true
      const restName = order.cart.restaurant?.name.toLowerCase() ?? ''
      const dishNames = order.cart.lines.map(line => line.dish.name.toLowerCase()).join(' ')
      return (
        restName.includes(q) ||
        dishNames.includes(q) ||
        order.order_id.toLowerCase().includes(q)
      )
    })
  }, [orders, statusFilter, searchText])

  const listed = orders.find(item => item.order_id === selectedId)
  const current = tracked && tracked.order_id === selectedId && (!listed || tracked.events.length >= listed.events.length)
    ? tracked : listed
  const eventMap = new Map(current?.events.map(item => [item.status, item.occurred_at]) ?? [])
  const currentStepIndex = current ? STEPS.indexOf(current.status as (typeof STEPS)[number]) : -1
  const cancelSeconds = current?.status === 'PLACED' ? Math.max(0, Math.ceil((Date.parse(current.placed_at) + 15000 - now) / 1000)) : 0
  useEffect(() => {
    if (hidden) return
    if (current?.status !== 'PLACED') return
    setNow(serverNow())
    const timer = window.setInterval(() => setNow(serverNow()), 1000)
    return () => window.clearInterval(timer)
  }, [current?.status, current?.placed_at, hidden])

  const reorderDestinationText = pendingReorder
    ? `${pendingReorder.items.map(i => `${i.quantity} × ${i.name}`).join(', ')} from ${pendingReorder.restaurantName}${
        pendingReorder.skipped.length ? ` (${pendingReorder.skipped.length} unavailable item skipped)` : ''
      }`
    : ''

  const celebrationBanner = celebration && (
    <OrderCelebration
      celebration={celebration}
      toast={hidden}
      onView={() => { setCelebration(null); onViewOrder?.(celebration.orderId) }}
      onDismiss={() => setCelebration(null)}
    />
  )

  return (
    <section
      id="orders-section"
      className={`view-surface view-wide ${hidden ? 'is-hidden' : ''}`}
      aria-label="Orders and live tracking"
      hidden={hidden}
    >
      {pendingReorder?.cart.restaurant && (
        <CartSwitchDialog
          from={pendingReorder.cart.restaurant.name}
          count={pendingReorder.cart.lines.reduce((total, line) => total + line.quantity, 0)}
          destination={reorderDestinationText}
          confirm={() =>
            commitReorder(
              pendingReorder.cart,
              pendingReorder.restaurantId,
              pendingReorder.items,
              'replace',
              pendingReorder.skipped,
              pendingReorder.restaurantName,
            )
          }
          cancel={() => setPendingReorder(null)}
        />
      )}

      {(hidden || celebration?.orderId !== current?.order_id) && celebrationBanner}

      <div className="view-header orders-heading">
        <div>
          <h1 className="view-title">Orders &amp; live tracking</h1>
        </div>
        <div className="view-header-actions">
          <button
            type="button"
            className="btn-soft btn-compact"
            aria-label="Refresh"
            onClick={() => setReloadTick(n => n + 1)}
            disabled={loading}
          >
            <RefreshCw aria-hidden size={14} className={loading ? 'spin' : ''} />
            <span className="hide-xs">Refresh</span>
          </button>
          {headerControls}
        </div>
      </div>
      <p className="muted-copy">Orders are simulated. Progress updates live, and there’s no real rider or GPS.</p>

      {error && (
        <p className="inline-alert" role="alert">
          <AlertCircle aria-hidden size={15} />
          <span>{error}</span>
        </p>
      )}

      {loading && !orders.length && <OrdersSkeleton />}

      {!orders.length && !loading && (
        <div className="empty-state empty-hero">
          <span className="empty-icon" aria-hidden="true">
            <Truck size={24} />
          </span>
          <h3>No simulated orders yet</h3>
          <p className="muted-copy">Add dishes to your cart and place a simulated order to follow its progress here.</p>
          <div className="empty-actions">
            {onBrowse && <button type="button" className="btn-primary" onClick={onBrowse}>Browse menus</button>}
            {onGoToChat && <button type="button" className="btn-soft" onClick={onGoToChat}>Ask Genie</button>}
          </div>
        </div>
      )}

      {orders.length > 0 && (
        <div className="tracker-layout">
          <div className="order-toolbar" aria-label="Filter order history">
            <div className="search-input-wrap order-search-wrap">
              <Search aria-hidden size={15} />
              <input
                type="search"
                aria-label="Search order history"
                placeholder="Search by restaurant, dish or order ID…"
                value={searchText}
                onChange={event => setSearchText(event.target.value)}
                maxLength={80}
              />
            </div>
            <div className="filter-pills" role="group" aria-label="Filter orders by status">
              {([
                ['all', `All (${filterCounts.all})`],
                ['active', `Active (${filterCounts.active})`],
                ['delivered', `Delivered (${filterCounts.delivered})`],
                ['cancelled', `Cancelled (${filterCounts.cancelled})`],
              ] as [StatusFilter, string][]).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  className={`filter-pill ${statusFilter === key ? 'is-active' : ''}`}
                  aria-pressed={statusFilter === key}
                  onClick={() => setStatusFilter(key)}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="tracker-grid">
            <div className="order-list-col">
              {filteredOrders.length === 0 ? (
                <div className="empty-state order-filter-empty">
                  <p className="muted-copy">No orders match your current filter.</p>
                  <button
                    type="button"
                    className="btn-soft btn-compact"
                    onClick={() => { setSearchText(''); setStatusFilter('all') }}
                  >
                    Clear filters
                  </button>
                </div>
              ) : (
                <ul className="order-list" aria-label="Past orders">
                  {filteredOrders.map(order => {
                    const isSelected = order.order_id === selectedId
                    const isCancelled = order.status === 'CANCELLED'
                    const leadDish = order.cart.lines[0]?.dish.name
                    const itemSummary = order.cart.lines
                      .slice(0, 2)
                      .map(line => `${line.quantity ?? 1}× ${line.dish.name}`)
                      .join(', ')
                    const extraLines = order.cart.lines.length > 2 ? ` +${order.cart.lines.length - 2} more` : ''
                    return (
                      <li key={order.order_id}>
                        <button
                          type="button"
                          className={`order-list-item ${isSelected ? 'is-active' : ''}`}
                          onClick={() => {
                            setSelectedId(order.order_id)
                            onSelectOrder?.(order.order_id)
                            // Narrow layouts show the tracking detail above the history list.
                            detailRef.current?.scrollIntoView({ block: 'nearest' })
                          }}
                          aria-pressed={isSelected}
                        >
                          <div className="order-item-row">
                            {leadDish && (
                              <span className="order-item-thumb" aria-hidden="true">
                                <FoodPhoto dishName={leadDish} compact iconFallback />
                              </span>
                            )}
                            <div className="order-item-body">
                              <div className="order-item-head">
                                <strong>{order.cart.restaurant?.name ?? 'Simulated order'}</strong>
                                <span className="tabular">{formatRupees(order.cart.total_paise ?? 0)}</span>
                              </div>
                              {itemSummary && (
                                <p className="order-item-dishes muted-copy">{itemSummary}{extraLines}</p>
                              )}
                              <div className="order-item-sub">
                                <span className={`badge ${isCancelled ? 'badge-danger' : order.status === 'DELIVERED' ? 'badge-veg' : 'badge-accent'}`}>
                                  {STEP_LABELS[order.status] ?? order.status}
                                </span>
                                <span className="tabular">{formatOrderWhen(order.placed_at)}</span>
                              </div>
                            </div>
                          </div>
                        </button>
                      </li>
                    )
                  })}
                </ul>
              )}
              {hasMore && (
                <button
                  type="button"
                  className="btn-soft btn-compact order-load-more"
                  disabled={loadingMore}
                  onClick={() => void loadMoreOrders()}
                >
                  {loadingMore ? 'Loading…' : 'Load more orders'}
                </button>
              )}
            </div>

            {current && (
              <div ref={detailRef} className={`tracker-detail status-${current.status.toLowerCase()}`}>
                <div className="tracker-detail-head">
                  <div>
                    <h3>{current.cart.restaurant?.name ?? 'Order receipt'}</h3>
                    <p className="muted-code">Order ID: {current.order_id}</p>
                  </div>
                  <div className="tracker-head-right">
                    <span className={`stream-pill stream-${streamState}`}>
                      <Radio aria-hidden size={12} />
                      <span>
                        {streamState === 'live'
                          ? 'Live'
                          : streamState === 'reconnecting' || streamState === 'waiting'
                            ? 'Reconnecting…'
                            : streamState === 'connecting'
                              ? 'Connecting…'
                              : streamState === 'ended'
                                ? 'Complete'
                                : streamState === 'error'
                                  ? 'Disconnected'
                                  : 'Idle'}
                      </span>
                    </span>
                    {current.cart.restaurant && current.cart.lines.length > 0 && (
                      <button
                        type="button"
                        className="btn-soft btn-compact"
                        disabled={reordering}
                        onClick={() => void startReorder(current)}
                      >
                        <RotateCcw aria-hidden size={14} className={reordering ? 'spin' : ''} />
                        <span>{reordering ? 'Checking menu…' : 'Reorder'}</span>
                      </button>
                    )}
                  </div>
                </div>

                {reorderNotice && (
                  <div className={`reorder-notice ${reorderNotice.kind === 'ok' ? 'is-ok' : 'is-warn'}`} role="status">
                    <span>{reorderNotice.text}</span>
                    {reorderNotice.kind === 'ok' && onOpenCart && (
                      <button type="button" className="btn-ghost btn-compact" onClick={onOpenCart}>
                        View cart
                      </button>
                    )}
                  </div>
                )}

                {!hidden && celebration?.orderId === current.order_id && celebrationBanner}

                <OrderProgress order={current} active={!hidden} />
                {(streamState === 'waiting' || streamState === 'reconnecting') && (
                  <p className="muted-copy stream-note" role="status">
                    {streamState === 'waiting'
                      ? 'Live tracking is busy. Your order is unaffected and updates resume by themselves.'
                      : 'Connection interrupted. Reconnecting to live updates…'}
                  </p>
                )}

                <div className="tracker-body">
                <ol className="lifecycle-steps" aria-label="Order status timeline">
                  {current.status === 'CANCELLED' ? (
                    <>
                      <li className="step is-done">
                        <span className="step-dot"><Clock aria-hidden size={14} /></span>
                        <div>
                          <strong>Placed</strong>
                          <small className="tabular">
                            {eventMap.get('PLACED') ? new Date(eventMap.get('PLACED')!).toLocaleTimeString() : 'Recorded'}
                          </small>
                        </div>
                      </li>
                      <li className="step is-cancelled">
                        <span className="step-dot"><Ban aria-hidden size={14} /></span>
                        <div>
                          <strong>Cancelled</strong>
                          <small className="tabular">
                            {eventMap.get('CANCELLED') ? new Date(eventMap.get('CANCELLED')!).toLocaleTimeString() : 'Recorded'}
                          </small>
                        </div>
                      </li>
                    </>
                  ) : (
                    STEPS.map((step, index) => {
                      const timestamp = eventMap.get(step)
                      const done = index <= currentStepIndex
                      const active = index === currentStepIndex
                      return (
                        <li key={step} className={`step ${done ? 'is-done' : ''} ${active ? 'is-current' : ''}`}>
                          <span className="step-dot"><StepIcon status={step} /></span>
                          <div>
                            <strong>{STEP_LABELS[step]}</strong>
                            <small className="tabular">
                              {timestamp ? new Date(timestamp).toLocaleTimeString() : 'Pending'}
                            </small>
                          </div>
                        </li>
                      )
                    })
                  )}
                </ol>

                <div className="tracker-receipt">
                <div className="tracker-items" aria-label="Ordered items">
                  <h4 className="tracker-subhead">Items in this order</h4>
                  <ul className="tracker-item-list">
                    {current.cart.lines.map(line => (
                      <li key={line.dish.id} className="tracker-item-row">
                        <span className="tracker-item-photo" aria-hidden="true">
                          <FoodPhoto dishName={line.dish.name} compact iconFallback />
                        </span>
                        <div className="tracker-item-info">
                          <strong>{line.dish.name}</strong>
                          <span className="muted-copy tabular">
                            {line.quantity ?? 1} × {formatRupees(line.unit_paise ?? 0)}
                          </span>
                        </div>
                        <span className="tabular tracker-item-price">{formatRupees(line.subtotal_paise ?? 0)}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                <div className="tracker-summary">
                  <p className="tracker-dest-line">
                    <MapPin aria-hidden size={14} />
                    <span>{placeName(current.destination ?? {})}</span>
                  </p>
                  <div className="tracker-totals tabular">
                    <span>Items {formatRupees((current.cart.total_paise ?? 0) - (current.cart.additional_fees_paise ?? 0))}</span>
                    <span>Fees {formatRupees(current.cart.additional_fees_paise ?? 0)} (simulated)</span>
                    <strong>Total {formatRupees(current.cart.total_paise ?? 0)}</strong>
                  </div>
                  {current.status === 'PLACED' && (
                    <>
                      <p className="muted-copy">
                        {cancelSeconds > 0
                          ? `Cancel available for about ${cancelSeconds}s`
                          : 'It may be too late to cancel. We’ll check when you try.'}
                      </p>
                      <button
                        type="button"
                        className="btn-danger-outline"
                        disabled={cancelling}
                        onClick={() => void cancelOrder(current.order_id)}
                      >
                        {cancelling ? 'Cancelling…' : 'Cancel simulated order'}
                      </button>
                    </>
                  )}
                  {cart?.restaurant && current.cart.restaurant && cart.restaurant.id !== current.cart.restaurant.id && (
                    <p className="muted-copy">
                      Reordering replaces your current cart from {cart.restaurant.name} only after confirmation.
                    </p>
                  )}
                </div>
                </div>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </section>
  )
}
