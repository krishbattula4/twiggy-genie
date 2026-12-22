import { useCallback, useEffect, useRef, useState } from 'react'
import {
  AlertCircle,
  Ban,
  CheckCircle2,
  ChefHat,
  Clock,
  PackageCheck,
  Radio,
  RefreshCw,
  Truck,
} from 'lucide-react'
import { account, AccountError, endpoint, formatRupees, type OrderReceipt } from '../api'
import { OrdersSkeleton } from './Skeletons'

const STEPS = ['PLACED', 'ACCEPTED', 'PREPARING', 'OUT_FOR_DELIVERY', 'DELIVERED'] as const
const TERMINAL = new Set(['DELIVERED', 'CANCELLED'])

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

type StreamState = 'idle' | 'connecting' | 'live' | 'reconnecting' | 'ended' | 'error'

export function OrderTracker({
  token,
  activeOrderId,
  refreshKey,
  hidden = false,
  onOrdersLoaded,
  onSelectOrder,
  onCancelled,
  onGoToChat,
}: {
  token: string
  activeOrderId?: string
  refreshKey: number
  hidden?: boolean
  onOrdersLoaded?: (orders: OrderReceipt[]) => void
  onSelectOrder?: (orderId: string) => void
  onCancelled?: (receipt: OrderReceipt) => void
  onGoToChat?: () => void
}) {
  const [orders, setOrders] = useState<OrderReceipt[]>([])
  const [selectedId, setSelectedId] = useState<string | undefined>(activeOrderId)
  const [tracked, setTracked] = useState<OrderReceipt | undefined>()
  const [streamState, setStreamState] = useState<StreamState>('idle')
  const [loading, setLoading] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const [error, setError] = useState('')
  const [reloadTick, setReloadTick] = useState(0)
  const onOrdersLoadedRef = useRef(onOrdersLoaded)
  onOrdersLoadedRef.current = onOrdersLoaded
  const streamAbortRef = useRef<AbortController | null>(null)

  useEffect(() => {
    if (activeOrderId) setSelectedId(activeOrderId)
  }, [activeOrderId])

  const loadOrders = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const list = await account<OrderReceipt[]>('/orders?limit=20&offset=0', 'GET', token)
      setOrders(list)
      onOrdersLoadedRef.current?.(list)
      setSelectedId(current => {
        if (current && list.some(item => item.order_id === current)) return current
        return list[0]?.order_id
      })
    } catch (err) {
      setError(err instanceof AccountError && err.status === 401
        ? 'Sign in again to view orders.'
        : 'Unable to load order history.')
    } finally {
      setLoading(false)
    }
  }, [token])

  useEffect(() => {
    void loadOrders()
  }, [loadOrders, refreshKey, reloadTick])

  useEffect(() => {
    if (!selectedId) {
      setTracked(undefined)
      setStreamState('idle')
      return
    }
    let cancelled = false
    let retryCount = 0
    let reconnectTimer: number | undefined
    let controller: AbortController | null = null

    async function connect() {
      if (cancelled || !selectedId) return
      controller = new AbortController()
      streamAbortRef.current = controller
      setStreamState(retryCount === 0 ? 'connecting' : 'reconnecting')
      try {
        const response = await fetch(endpoint(`/orders/${encodeURIComponent(selectedId)}/stream`), {
          method: 'GET',
          cache: 'no-store',
          credentials: 'omit',
          redirect: 'error',
          headers: {
            Authorization: 'Bearer ' + token,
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
        if (!response.ok || !response.body) {
          throw new Error('stream_unavailable')
        }
        if (!cancelled) {
          setStreamState('live')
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
                setTracked(payload)
                setOrders(prev => prev.map(item => (item.order_id === payload.order_id ? payload : item)))
                if (TERMINAL.has(payload.status)) {
                  finished = true
                }
              } else if (currentEvent === 'tracking_complete') {
                finished = true
                setStreamState('ended')
              } else if (currentEvent === 'reconnect') {
                throw new Error('reconnect_requested')
              } else if (currentEvent === 'error') {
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
  }, [selectedId, token, reloadTick])

  async function cancelOrder(orderId: string) {
    setCancelling(true)
    setError('')
    streamAbortRef.current?.abort()
    try {
      const updated = await account<OrderReceipt>(`/orders/${encodeURIComponent(orderId)}/cancel`, 'POST', token)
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

  const current = tracked?.order_id === selectedId
    ? tracked
    : orders.find(item => item.order_id === selectedId)
  const eventMap = new Map(current?.events.map(item => [item.status, item.occurred_at]) ?? [])
  const currentStepIndex = current ? STEPS.indexOf(current.status as (typeof STEPS)[number]) : -1

  return (
    <section
      id="orders-section"
      className={`view-surface view-wide ${hidden ? 'is-hidden' : ''}`}
      aria-label="Orders and live tracking"
      hidden={hidden}
    >
      <div className="view-header">
        <div>
          <h1 className="view-title">Orders &amp; live tracking</h1>
          <p className="muted-copy">Simulated order lifecycle via authenticated SSE. No GPS movement is fabricated.</p>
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
        <div className="tracker-grid">
          <ul className="order-list" aria-label="Past orders">
            {orders.map(order => {
              const isSelected = order.order_id === selectedId
              const isCancelled = order.status === 'CANCELLED'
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
                    <div className="order-item-head">
                      <strong>{order.cart.restaurant?.name ?? 'Simulated order'}</strong>
                      <span className="tabular">{formatRupees(order.cart.total_paise)}</span>
                    </div>
                    <div className="order-item-sub">
                      <span className={`badge ${isCancelled ? 'badge-danger' : order.status === 'DELIVERED' ? 'badge-veg' : 'badge-accent'}`}>
                        {STEP_LABELS[order.status] ?? order.status}
                      </span>
                      <span className="tabular">
                        {new Date(order.placed_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                      </span>
                    </div>
                  </button>
                </li>
              )
            })}
          </ul>

          {current && (
            <div className="tracker-detail">
              <div className="tracker-detail-head">
                <div>
                  <h3>{current.cart.restaurant?.name ?? 'Order receipt'}</h3>
                  <p className="muted-code">{current.order_id}</p>
                </div>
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
              </div>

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

              <div className="tracker-summary">
                <p>
                  {current.destination.address_text ?? 'Simulated destination'} · {current.destination.city}
                </p>
                <p className="tabular">
                  {current.cart.lines.map(line => `${line.quantity}× ${line.dish.name}`).join(', ')} ·{' '}
                  <strong>{formatRupees(current.cart.total_paise)}</strong>
                </p>
                {current.status === 'PLACED' && (
                  <button
                    type="button"
                    className="btn-danger-outline"
                    disabled={cancelling}
                    onClick={() => void cancelOrder(current.order_id)}
                  >
                    {cancelling ? 'Cancelling…' : 'Cancel simulated order'}
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  )
}
