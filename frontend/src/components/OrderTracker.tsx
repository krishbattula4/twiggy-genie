import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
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
  Sparkles,
  Truck,
} from 'lucide-react'
import {
  account,
  type CustomerSession,
  AccountError,
  formatEta,
  formatRupees,
  type Cart,
  type OrderReceipt,
  type Page,
} from '../api'
import { CartSwitchDialog } from './CartSwitchDialog'
import { FoodPhoto } from './FoodPhoto'
import { OrdersSkeleton } from './Skeletons'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const
const TERMINAL = new Set(['DELIVERED', 'CANCELLED'])
const PAGE_SIZE = 20

const STEP_LABELS: Record<string, string> = {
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

function computeSimulatedProgress(order: OrderReceipt, now: number): {
  percent: number
  label: string
  stage: 'placed' | 'accepted' | 'preparing' | 'transit' | 'delivered' | 'cancelled'
} {
  if (order.status === 'CANCELLED') {
    return { percent: 0, label: 'Order cancelled · simulation stopped', stage: 'cancelled' }
  }
  if (order.status === 'DELIVERED') {
    return { percent: 100, label: 'Delivered (simulated)', stage: 'delivered' }
  }
  if (order.status === 'PLACED') {
    return { percent: 4, label: 'Waiting for kitchen acceptance (simulated)', stage: 'placed' }
  }
  if (order.status === 'ACCEPTED') {
    return { percent: 18, label: 'Kitchen accepted · starting prep (simulated)', stage: 'accepted' }
  }
  if (order.status === 'PREPARING') {
    return { percent: 36, label: 'Cooking in the kitchen (simulated)', stage: 'preparing' }
  }
  // OUT_FOR_DELIVERY: interpolate strictly from the server-recorded event timestamp and simulated travel ETA.
  const travelMinutes = order.cart.eta?.travel_minutes
  const outEvent = order.events.find(item => item.status === 'OUT_FOR_DELIVERY')
  if (travelMinutes != null && travelMinutes > 0 && outEvent) {
    const elapsedMs = Math.max(0, now - Date.parse(outEvent.occurred_at))
    const totalMs = travelMinutes * 60_000
    const ratio = Math.min(1, elapsedMs / totalMs)
    const percent = Math.round(42 + ratio * 52)
    return {
      percent,
      label: `On the way · simulated progress (${Math.round(ratio * 100)}% of ${travelMinutes} min est.)`,
      stage: 'transit',
    }
  }
  return { percent: 68, label: 'On the way · simulated progress (no ETA)', stage: 'transit' }
}

function CookingPotSvg({ active }: { active: boolean }) {
  return (
    <span className={`sim-kitchen-pot ${active ? 'is-cooking' : ''}`} aria-hidden="true">
      <svg width="34" height="34" viewBox="0 0 36 36" fill="none" focusable="false">
        <path className="steam-wisp steam-wisp-1" d="M12.5 14C11.2 11.5 13.8 9.8 12.6 7" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        <path className="steam-wisp steam-wisp-2" d="M18 13.5C16.7 10.6 19.4 8.6 18.1 5.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        <path className="steam-wisp steam-wisp-3" d="M23.5 14C22.2 11.5 24.8 9.8 23.6 7" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        <rect x="8.5" y="16.5" width="19" height="11.5" rx="4.5" fill="var(--surface)" stroke="currentColor" strokeWidth="2" />
        <path d="M5.5 19.5H8.5M27.5 19.5H30.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        <path d="M12.5 16.5H23.5" stroke="var(--accent)" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M10.5 31H25.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" opacity="0.45" />
      </svg>
    </span>
  )
}

function ScooterSvg() {
  return (
    <svg width="34" height="24" viewBox="0 0 38 26" fill="none" focusable="false" aria-hidden="true">
      <circle cx="9" cy="20" r="4" fill="var(--surface)" stroke="currentColor" strokeWidth="2.1" />
      <circle cx="9" cy="20" r="1.4" fill="var(--accent)" />
      <circle cx="29" cy="20" r="4" fill="var(--surface)" stroke="currentColor" strokeWidth="2.1" />
      <circle cx="29" cy="20" r="1.4" fill="var(--accent)" />
      <path d="M13 20H21L24.5 13.5H27.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M7.5 15.5C9.5 12.2 14.2 12 17.8 14L20.5 18.5H9.5" fill="var(--accent-soft)" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <rect x="5" y="6.5" width="9.5" height="7" rx="2" fill="var(--accent-fill)" />
      <path d="M8 9.2H11.5" stroke="var(--accent-ink)" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M23.5 9.5L26 10.5L28 16.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="30" cy="11.5" r="2.2" fill="var(--warn)" />
      <path className="scooter-puff" d="M2.2 19.5H4.2M1 16.8H3.4" stroke="var(--quiet)" strokeWidth="1.5" strokeLinecap="round" opacity="0.65" />
    </svg>
  )
}

type StatusFilter = 'all' | 'active' | 'delivered' | 'cancelled'
type StreamState = 'idle' | 'connecting' | 'live' | 'reconnecting' | 'ended' | 'error'
export type TrackingStatus = { orderId?: string; state: StreamState; error: string }

type PendingReorder = {
  cart: Cart
  restaurantId: string
  restaurantName: string
  items: { dish_id: string; name: string; quantity: number }[]
  skipped: { name: string; reason: string }[]
}

type Celebration = {
  orderId: string
  kind: 'placed' | 'delivered'
  restaurant: string
  at: number
}

const SPARK_ANGLES = [0, 45, 90, 135, 180, 225, 270, 315]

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
  const [now, setNow] = useState(Date.now())
  const [celebration, setCelebration] = useState<Celebration | null>(null)

  const shouldTrack = visible && (!hidden || followInChat)
  const onOrdersLoadedRef = useRef(onOrdersLoaded)
  onOrdersLoadedRef.current = onOrdersLoaded
  const streamAbortRef = useRef<AbortController | null>(null)
  const loadGeneration = useRef(0)
  const rateLimitedUntil = useRef(0)
  const activeOrderRef = useRef(activeOrderId)
  activeOrderRef.current = activeOrderId
  const seenStatusesRef = useRef<Map<string, string> | null>(null)
  const celebratedRef = useRef<Set<string>>(new Set())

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
    const timer = window.setTimeout(() => {
      setCelebration(current => (current?.at === celebration.at ? null : current))
    }, 3600)
    return () => window.clearTimeout(timer)
  }, [celebration])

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
    let retryCount = 0
    let resumedAfterExpiry = false
    let reconnectTimer: number | undefined
    let controller: AbortController | null = null

    async function connect() {
      if (cancelled || !selectedId) return
      if (Date.now() < rateLimitedUntil.current) {
        setStreamState('error')
        setError('Tracking is rate limited. Wait before refreshing.')
        return
      }
      controller = new AbortController()
      streamAbortRef.current = controller
      setStreamState(retryCount === 0 ? 'connecting' : 'reconnecting')
      try {
        const response = await token.request(`/orders/${encodeURIComponent(selectedId)}/stream`, {
          method: 'GET',
          cache: 'no-store',
          credentials: 'omit',
          redirect: 'error',
          headers: {
            Accept: 'text/event-stream',
          },
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(100000)]),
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
          if (!cancelled) {
            const retry = response.headers.get('Retry-After')
            const delay = retry && /^\d+$/.test(retry) ? Number(retry) * 1000 : retry ? Date.parse(retry) - Date.now() : 60000
            rateLimitedUntil.current = Date.now() + (Number.isFinite(delay) ? Math.max(1000, delay) : 60000)
            setStreamState('error')
            setError('Tracking is rate limited. Wait before refreshing.')
          }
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
        let buffer = ''
        let currentEvent = ''
        let finished = false
        while (!cancelled) {
          const chunk = await reader.read()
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
                inspectTransitions([payload])
                setTracked(previous => previous?.order_id === payload.order_id && previous.events.length > payload.events.length ? previous : payload)
                setOrders(prev => prev.some(item => item.order_id === payload.order_id)
                  ? prev.map(item => item.order_id === payload.order_id && item.events.length <= payload.events.length ? payload : item)
                  : [payload, ...prev])
                if (TERMINAL.has(payload.status)) {
                  finished = true
                }
              } else if (currentEvent === 'tracking_complete') {
                finished = true
                setStreamState('ended')
              } else if (currentEvent === 'reconnect') {
                retryCount = 0
                controller?.abort()
                reconnectTimer = window.setTimeout(() => { void connect() }, 500)
                return
              } else if (currentEvent === 'error') {
                // A tab suspended mid-stream can resume after the server has closed
                // that bearer. Reauthorize once and reconnect to the same order.
                if (payload.code === 'authentication_required' && !resumedAfterExpiry) {
                  resumedAfterExpiry = true
                  if (await token.resumeTracking()) {
                    if (cancelled) return
                    controller?.abort()
                    reconnectTimer = window.setTimeout(() => { void connect() }, 500)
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
      } catch {
        if (cancelled || controller?.signal.aborted) return
        if (retryCount >= 4) {
          setStreamState('error')
          setError('Live tracking disconnected. Click refresh to reconnect.')
          return
        }
        retryCount += 1
        setStreamState('reconnecting')
        const delayMs = Math.min(8000, 1000 * 2 ** (retryCount - 1))
        controller?.abort()
        reconnectTimer = window.setTimeout(() => {
          void connect()
        }, delayMs)
      }
    }

    void connect()
    return () => {
      cancelled = true
      if (reconnectTimer !== undefined) window.clearTimeout(reconnectTimer)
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
          text: err instanceof AccountError ? err.message : 'Unable to revalidate this order right now.',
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
  const simProgress = current ? computeSimulatedProgress(current, now) : null
  const isPreparing = current?.status === 'PREPARING'
  const isInTransit = current?.status === 'OUT_FOR_DELIVERY'
  const isDelivered = current?.status === 'DELIVERED'

  useEffect(() => {
    if (hidden) return
    if (current?.status !== 'PLACED' && current?.status !== 'OUT_FOR_DELIVERY') return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [current?.status, current?.placed_at, hidden])

  const reorderDestinationText = pendingReorder
    ? `${pendingReorder.items.map(i => `${i.quantity} × ${i.name}`).join(', ')} from ${pendingReorder.restaurantName}${
        pendingReorder.skipped.length ? ` (${pendingReorder.skipped.length} unavailable item skipped)` : ''
      }`
    : ''

  const celebrationBanner = celebration && !hidden ? (
    <div
      className={`order-celebration celebration-${celebration.kind}`}
      role="status"
      aria-live="polite"
    >
      <span className="celebration-burst" aria-hidden="true">
        {SPARK_ANGLES.map(angle => (
          <i key={angle} style={{ ['--spark-angle' as string]: `${angle}deg` }} />
        ))}
      </span>
      <Sparkles aria-hidden size={18} className="celebration-icon" />
      <div>
        <strong>
          {celebration.kind === 'delivered'
            ? 'Simulated order delivered!'
            : 'Simulated order placed!'}
        </strong>
        <p className="muted-copy">
          {celebration.kind === 'delivered'
            ? `${celebration.restaurant} order reached the simulated destination.`
            : `Tracking live SSE lifecycle updates from ${celebration.restaurant}.`}
        </p>
      </div>
    </div>
  ) : null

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

      {celebration && celebration.orderId !== current?.order_id && celebrationBanner}

      <div className="view-header orders-heading">
        <div>
          <h1 className="view-title">Orders &amp; live tracking</h1>
        </div>
        <button
          type="button"
          className="btn-soft btn-compact"
          onClick={() => setReloadTick(n => n + 1)}
          disabled={loading}
        >
          <RefreshCw aria-hidden size={14} className={loading ? 'spin' : ''} />
          <span>Refresh</span>
        </button>
      </div>
      <p className="muted-copy">Simulated progress follows live server updates. No GPS tracking.</p>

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
          <p className="muted-copy">Review a basket with Genie to follow real SSE lifecycle updates here.</p>
          {onGoToChat && (
            <button type="button" className="btn-primary" onClick={onGoToChat}>
              Ask Genie
            </button>
          )}
        </div>
      )}

      {orders.length > 0 && (
        <>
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
              <div className={`tracker-detail status-${current.status.toLowerCase()}`}>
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
                          ? 'SSE live'
                          : streamState === 'reconnecting'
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

                {celebration && celebration.orderId === current.order_id && celebrationBanner}

                {simProgress && (
                  <div
                    className={`sim-route-card sim-${simProgress.stage}`}
                    aria-label="Simulated delivery progress"
                  >
                    <div className="sim-route-head">
                      <span className="sim-route-status">
                        {isPreparing ? (
                          <CookingPotSvg active />
                        ) : isDelivered ? (
                          <PackageCheck aria-hidden size={18} className="sim-delivered-icon" />
                        ) : isInTransit ? (
                          <Truck aria-hidden size={17} className="sim-transit-icon" />
                        ) : current.status === 'CANCELLED' ? (
                          <Ban aria-hidden size={18} className="sim-cancelled-icon" />
                        ) : (
                          <Clock aria-hidden size={16} />
                        )}
                        <span>{simProgress.label}</span>
                      </span>
                      <span className="sim-badge">Simulated · no GPS</span>
                    </div>

                    {current.status !== 'CANCELLED' && (
                      <div className="sim-track-stage" aria-hidden="true">
                        <div className="sim-track-rail">
                          <div
                            className="sim-track-fill"
                            style={{ width: `${simProgress.percent}%` }}
                          />
                        </div>
                        <div className="sim-track-stops">
                          <span className={`sim-stop ${currentStepIndex >= 0 ? 'is-lit' : ''}`} style={{ left: '4%' }} />
                          <span className={`sim-stop ${currentStepIndex >= 2 ? 'is-lit' : ''}`} style={{ left: '36%' }} />
                          <span className={`sim-stop ${currentStepIndex >= 3 ? 'is-lit' : ''}`} style={{ left: '68%' }} />
                          <span className={`sim-stop ${currentStepIndex >= 4 ? 'is-lit' : ''}`} style={{ left: '96%' }} />
                        </div>
                        <div
                          className={`sim-scooter ${isInTransit ? 'is-moving' : ''} ${isDelivered ? 'is-arrived' : ''}`}
                          style={{ left: `${Math.min(96, Math.max(4, simProgress.percent))}%` }}
                        >
                          <ScooterSvg />
                        </div>
                        <div className="sim-track-labels">
                          <span>Kitchen</span>
                          <span>Preparing</span>
                          <span>On the way</span>
                          <span>Delivered</span>
                        </div>
                      </div>
                    )}
                    {current.cart.eta && current.status !== 'CANCELLED' && current.status !== 'DELIVERED' && (
                      <p className="muted-copy sim-eta-note tabular">{formatEta(current.cart.eta)}</p>
                    )}
                  </div>
                )}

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
                    <span>{current.destination?.address_text ?? 'Simulated destination'}{current.destination?.city ? ` · ${current.destination.city}` : ''}</span>
                  </p>
                  <div className="tracker-totals tabular">
                    <span>Items {formatRupees((current.cart.total_paise ?? 0) - (current.cart.additional_fees_paise ?? 0))}</span>
                    <span>Additional fees {formatRupees(current.cart.additional_fees_paise ?? 0)} (simulated)</span>
                    <strong>Total {formatRupees(current.cart.total_paise ?? 0)}</strong>
                  </div>
                  {current.status === 'PLACED' && (
                    <>
                      <p className="muted-copy">
                        {cancelSeconds > 0
                          ? `Cancel available for about ${cancelSeconds}s`
                          : 'Cancellation window may have ended. Status is checked by the server.'}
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
            )}
          </div>
        </>
      )}
    </section>
  )
}
