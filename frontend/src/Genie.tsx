import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import {
  AlertCircle,
  ArrowDown,
  ArrowUpRight,
  Ban,
  CheckCircle2,
  MapPin,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Square,
  Trash2,
  Truck,
} from 'lucide-react'
import {
  account,
  type CustomerSession,
  formatEta,
  serverNow,
  formatRupees,
  type Cart,
  type OrderReceipt,
  type Page,
  type Preview,
  type TraceEntry,
} from './api'
import { AI_LABEL, AiAssist, aiStatus, NOTICE, type AiState } from './components/AiAssist'
import { ChoiceStrip } from './components/ChoiceStrip'
import { FoodCard } from './components/FoodCard'
import { GenieMascot } from './components/GenieMascot'
import { VoiceControls } from './components/VoiceControls'
import { ConfirmDialog } from './components/ConfirmDialog'
import { CartSwitchDialog } from './components/CartSwitchDialog'
import { OrderProgress } from './components/OrderProgress'
import type { TrackingStatus } from './components/OrderTracker'
import type { PastOrderMemory } from './components/PreferenceMemory'

export type HistoryRecord = {
  request_id: string
  at?: string
  replies: string[]
  intent: string
  user_text?: string | null
  /** Why the server kept no text: personal details, or simply words it doesn't save. */
  withheld?: 'sensitive' | 'unsaved'
  /** Typed on this page and not saved. Never sent back to the server. */
  typed?: string
  attempts?: { outcome?: string; used?: boolean }[]
  pending?: boolean
  error?: string
  tools: TraceEntry[]
  cards?: Page['matches']
  order_id?: string
  clarification?: string
}

/** Only a message the server found harmless may still be shown from this page's memory. */
export function turnText(item: HistoryRecord) {
  if (item.user_text != null) return item.user_text
  if (item.withheld === 'unsaved') return item.typed ?? 'Message not saved'
  return item.user_text === null ? 'Message omitted for privacy' : 'Earlier message not retained'
}

/** Whether AI took part in this answer, not whether it was available. */
function turnMode(item: HistoryRecord) {
  const last = item.attempts?.at(-1)
  if (!last) return 'Local reply'
  return last.outcome === 'ok' && last.used !== false ? 'AI-assisted reply' : 'Local reply. AI didn’t help this time.'
}

type Review = { stage: number; quote: Preview; action: string }
type State = AiState & {
  session: string
  revision: number
  busy: boolean
  active_budget_paise?: number | null
  history: HistoryRecord[]
  cards: Page['matches']
  cards_turn?: string | null
  review?: Review
  order?: string
  cart_switch?: {
    action: string
    cart_id: string
    cart_version: number
    from_restaurant: string
    to_restaurant: string
    item_count: number
    dish_name: string
    quantity: number
    summary?: string
  } | null
}
type Update = TraceEntry & {
  type: string
  seq: number
  request_id: string
  elapsed_ms?: number
  label: string
  cart: Cart
  text: string
  message: string
  receipt: OrderReceipt
}

const PROMPTS = [
  { text: '300 rupaye ke andar kuch veg suggest karo', tag: 'Hinglish' },
  { text: 'Suggest mild vegetarian food under ₹650', tag: 'Budget' },
  { text: 'Cart dikhao', tag: 'Cart' },
]

function Summary({ cart }: { cart: Cart }) {
  return (
    <div className="review-summary">
      <strong>{cart.restaurant?.name} · <span className="tabular">{formatRupees(cart.total_paise)}</span></strong>
      <ul className="review-lines">
        {cart.lines.map(line => (
          <li key={line.dish.id} className="tabular">
            {line.quantity} × {line.dish.name} at {formatRupees(line.unit_paise)} each
          </li>
        ))}
      </ul>
      <p className="muted-copy">
        {formatEta(cart.eta)}
      </p>
    </div>
  )
}

export function Genie({
  token,
  onCart,
  cart,
  orders = [],
  tracking,
  memory,
  onEnableMemory,
  contextVersion,
  hidden = false,
  headerControls,
  notice,
  onInspectTrace,
  onTraceUpdate,
  onHistoryChange,
  onOrderEvent,
  onChatOrderChange,
  onRefreshTracking,
}: {
  token: CustomerSession
  onCart: (value: Cart) => void
  contextVersion?: string
  cart?: Cart
  orders?: OrderReceipt[]
  tracking?: TrackingStatus
  memory?: PastOrderMemory
  onEnableMemory?: () => void
  hidden?: boolean
  headerControls?: ReactNode
  notice?: ReactNode
  onInspectTrace?: () => void
  onTraceUpdate?: (entries: TraceEntry[], live: boolean) => void
  onHistoryChange?: (items: HistoryRecord[], ai: boolean) => void
  onOrderEvent?: (orderId: string, status?: string) => void
  onChatOrderChange?: (orderId?: string) => void
  onRefreshTracking?: () => void
}) {
  const [data, setData] = useState<State>()
  const [input, setInput] = useState('')
  const [now, setNow] = useState(Date.now())
  const [voiceStatus, setVoiceStatus] = useState('')
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [switchOpen, setSwitchOpen] = useState(false)
  const [switchNotice, setSwitchNotice] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [events, setEvents] = useState<string[]>([])
  const [pending, setPending] = useState<{ id: string; text: string; unrecorded?: boolean }>()
  const [receipt, setReceipt] = useState<OrderReceipt>()
  const [lapsed, setLapsed] = useState(false)
  const stop = useRef<AbortController | null>(null)
  // What was typed on this page, by turn. It is gone after Delete chat, a refresh or sign-out.
  const typed = useRef(new Map<string, string>())
  const transcript = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const prevHiddenRef = useRef(hidden)
  const traceCallbackRef = useRef(onTraceUpdate)
  traceCallbackRef.current = onTraceUpdate
  const historyCallbackRef = useRef(onHistoryChange)
  historyCallbackRef.current = onHistoryChange

  const chatOrderId = receipt?.order_id ?? data?.order
  const trackedOrder = orders.find(item => item.order_id === chatOrderId)
  const liveReceipt = trackedOrder && (!receipt || trackedOrder.events.length >= receipt.events.length)
    ? trackedOrder : receipt
  const currentTracking = tracking?.orderId === chatOrderId ? tracking : undefined
  const terminal = liveReceipt?.status === 'DELIVERED' || liveReceipt?.status === 'CANCELLED'
  const placed = liveReceipt?.status === 'PLACED'

  useEffect(() => { onChatOrderChange?.(chatOrderId) }, [chatOrderId, onChatOrderChange])

  useEffect(() => {
    // Renewal keeps this sign-in's consent. The server decides, so ask instead of assuming.
    token.onRotation = () => { window.setTimeout(() => void refreshAi(), 0) }
    return () => { token.onRotation = undefined }
  }, [token])

  const load = () => account<State>('/genie', 'GET', token)
  const withTyped = (items: HistoryRecord[]) => items.map(item => ({ ...item, typed: typed.current.get(item.request_id) }))

  async function refreshAi() {
    const off = { ai: false, ai_status: undefined, cloudflare_consented: false, cloudflare_until: null }
    const fresh = await load().catch(() => undefined)
    setData(previous => previous && {
      ...previous,
      ...(fresh ? {
        ai: fresh.ai, ai_status: fresh.ai_status, cloudflare_offer: fresh.cloudflare_offer,
        cloudflare_consented: fresh.cloudflare_consented, cloudflare_until: fresh.cloudflare_until,
      } : off),
    })
  }

  // Consent ends by itself. Say so when it does, not at the next message.
  const until = data?.cloudflare_consented ? data.cloudflare_until : undefined
  useEffect(() => {
    if (!until) return
    const wait = Math.max(0, Date.parse(until) - serverNow()) + 1000
    const timer = window.setTimeout(() => { setLapsed(true); void refreshAi() }, wait)
    return () => window.clearTimeout(timer)
  }, [until])

  async function changeConsent() {
    if (!data || busy) return
    setBusy(true)
    setError('')
    try {
      setLapsed(false)
      if (data.cloudflare_consented) {
        await account('/genie/cloudflare-consent', 'DELETE', token)
      } else {
        await account('/genie/cloudflare-consent', 'PUT', token, {
          accepted: true,
          // A server from before versioned notices names none. It accepts only the first version.
          notice: data.cloudflare_notice ? NOTICE : 'workers-ai-v1',
        })
      }
      setData(await load())
    } catch {
      setError('Could not verify your AI preference. Refresh to check its status.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    let active = true
    account<State>('/genie', 'GET', token).then(value => {
      if (active) setData(value)
    }).catch(() => {
      if (active) setError('Conversation unavailable.')
    })
    return () => {
      active = false
      stop.current?.abort()
    }
  }, [token])

  useEffect(() => {
    if (!data) return
    historyCallbackRef.current?.(withTyped(data.history), aiStatus(data) === 'ready')
    const lastTurn = [...data.history].reverse().find(item => item.tools.length > 0)
    const lastTools = lastTurn
      ? lastTurn.tools.map(tool => ({ ...tool, request_id: lastTurn.request_id, at: lastTurn.at }))
      : []
    if (!busy) {
      traceCallbackRef.current?.(lastTools, false)
    }
  }, [data, busy])

  useEffect(() => {
    if (prevHiddenRef.current && !hidden && !busy) {
      inputRef.current?.focus({ preventScroll: true })
    }
    prevHiddenRef.current = hidden
  }, [hidden, busy])

  // Reading position. The chat follows new content only while the reader is at the latest message.
  const thread = useRef<HTMLDivElement>(null)
  const follow = useRef(true)
  const anchorTurn = useRef<string | null>(null)
  const placedAt = useRef(0)
  const visible = useRef(false)
  const settledHeight = useRef(0)
  const touchedAt = useRef(0)
  const [away, setAway] = useState(false)
  const [unseen, setUnseen] = useState(false)

  const settle = useCallback(() => {
    const box = transcript.current
    if (!box?.clientHeight) { visible.current = false; return }
    const returning = !visible.current
    visible.current = true
    settledHeight.current = box.scrollHeight
    if (!box.querySelector('[data-turn]')) {
      // The welcome screen starts at its top.
      setAway(false)
      return
    }
    if (follow.current) {
      const latest = box.scrollHeight - box.clientHeight
      const turn = anchorTurn.current ? box.querySelector<HTMLElement>(`[data-turn="${anchorTurn.current}"]`) : null
      let top = latest
      if (turn) {
        // Show what this reply produced: its options, the approval it asks for or the order it placed.
        // An active order below never hides a newer reply, and a long reply starts at its question.
        const edge = box.getBoundingClientRect().top - box.scrollTop
        const start = (node: HTMLElement) => node.getBoundingClientRect().top - edge - 12
        const result = turn.querySelector<HTMLElement>('.choices-block') ?? box.querySelector<HTMLElement>('.review-card')
          ?? (turn.dataset.order ? box.querySelector<HTMLElement>('.receipt-card') : null)
        const end = result ? start(result) + result.offsetHeight + 36 - box.clientHeight : 0
        top = !result ? start(turn) : end > start(result) ? start(result) : Math.max(start(turn), end)
        top = Math.max(0, Math.min(latest, top))
      }
      // Never animated: positions in between would look like the reader scrolling away.
      box.scrollTo({ top, behavior: 'instant' })
      placedAt.current = box.scrollTop
    } else if (returning) box.scrollTo({ top: placedAt.current, behavior: 'instant' })
    setAway(box.scrollHeight - box.scrollTop - box.clientHeight > 64)
  }, [])

  const jumpToLatest = useCallback(() => {
    follow.current = true
    anchorTurn.current = null
    setUnseen(false)
    settle()
  }, [settle])

  useEffect(() => {
    const box = transcript.current
    if (!box || !thread.current) return
    const observer = new ResizeObserver(settle)
    observer.observe(box)
    observer.observe(thread.current)
    const read = () => {
      if (!box.clientHeight || Math.abs(box.scrollTop - placedAt.current) < 2) return
      // Content that shrinks also moves the scroll position. Only the reader may stop following.
      const byReader = performance.now() - touchedAt.current <= 500
      if (box.scrollHeight !== settledHeight.current && !byReader) return
      placedAt.current = box.scrollTop
      const near = box.scrollHeight - box.scrollTop - box.clientHeight <= 64
      follow.current = near
      if (!near || byReader) anchorTurn.current = null
      if (near) setUnseen(false)
      setAway(!near)
    }
    const touch = () => { touchedAt.current = performance.now() }
    const inputs = ['wheel', 'touchmove', 'pointerdown', 'keydown']
    box.addEventListener('scroll', read, { passive: true })
    inputs.forEach(name => box.addEventListener(name, touch, { passive: true }))
    return () => {
      observer.disconnect()
      box.removeEventListener('scroll', read)
      inputs.forEach(name => box.removeEventListener(name, touch))
    }
  }, [settle])

  // Replies, tools and tracking never move someone who is reading earlier messages.
  useEffect(() => {
    if (!follow.current) setUnseen(true)
  }, [data?.revision, events.length, liveReceipt?.status])

  async function recover(clear = false) {
    setBusy(true)
    setError('')
    try {
      if (clear) jumpToLatest()
      if (clear && data) {
        await account('/genie', 'DELETE', token, { session: data.session, revision: data.revision })
        setReceipt(undefined)
        typed.current.clear()
      }
      setData(await load())
      onCart(await account<Cart>('/cart', 'GET', token))
      setEvents([])
      setPending(undefined)
      if (clear) traceCallbackRef.current?.([], false)
    } catch {
      setError('Unable to sync. Refresh or sign in again.')
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    setData(current => current ? { ...current, review: undefined } : current)
  }, [contextVersion])

  const review = data?.review
  const proposal = data?.cart_switch
  const switchItems = proposal && (proposal.summary ?? `${proposal.quantity} × ${proposal.dish_name}`)
  const canSwitch = proposal && proposal.cart_id === cart?.cart_id && proposal.cart_version === cart?.version

  async function decideSwitch(accepted: boolean) {
    if (!data || !proposal) return
    const result = await account<{ cart: Cart | null; revision: number }>('/genie/cart-switch', 'POST', token, {
      session: data.session, revision: data.revision, action: proposal.action, accepted,
    })
    setData(current => current?.revision === data.revision
      ? { ...current, revision: result.revision, cart_switch: null, review: accepted ? undefined : current.review }
      : current)
    if (result.cart) onCart(result.cart)
    setSwitchNotice(result.cart?.restaurant ? `Cart switched to ${result.cart.restaurant.name}.` : 'Current cart kept.')
    setSwitchOpen(false)
  }
  useEffect(() => {
    if (!data?.busy || busy) return
    let active = true
    const timer = window.setTimeout(async () => {
      try {
        const fresh = await account<State>('/genie', 'GET', token)
        if (!active) return
        if (!fresh.busy) {
          const current = await account<Cart>('/cart', 'GET', token)
          if (!active) return
          setPending(current => current && !fresh.history.some(item => item.request_id === current.id) ? { ...current, unrecorded: true } : undefined)
          setEvents([])
          onCart(current)
          setError('Conversation and cart synced. Check orders before resubmitting an interrupted request.')
        }
        setData(fresh)
      } catch {
        if (active) setError('Unable to refresh the turn. Use Refresh conversation.')
      }
    }, 2000)
    return () => { active = false; window.clearTimeout(timer) }
    // A saved busy state is polled until its bounded server lease expires.
  }, [data, busy, token])
  useEffect(() => {
    if (!review && !placed) return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [review, placed])
  const valid =
    review &&
    review.quote.cart.cart_id === cart?.cart_id &&
    review.quote.cart.version === cart?.version &&
    Date.parse(review.quote.expires_at) > now

  async function send(text: string) {
    if (!data || data.busy || busy || !text.trim() || stop.current) return
    setInput('')
    setSwitchNotice('')
    setBusy(true)
    setError('')
    setEvents([])
    const liveTraces: TraceEntry[] = []
    const startMap = new Map<string, number>()
    traceCallbackRef.current?.([], true)
    const controller = new AbortController()
    stop.current = controller
    const id = crypto.randomUUID()
    follow.current = true
    // A press on a chat button just before sending is not the reader scrolling away.
    touchedAt.current = -Infinity
    anchorTurn.current = id
    setUnseen(false)
    setPending({ id, text })
    typed.current.set(id, text)
    if (typed.current.size > 20) typed.current.delete(typed.current.keys().next().value!)
    const turnAt = new Date().toISOString()
    try {
      const response = await token.request('/genie/turn', {
        method: 'POST',
        cache: 'no-store',
        credentials: 'omit',
        redirect: 'error',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          session: data.session,
          revision: data.revision,
          request_id: id,
          text,
          action: valid ? review.action : null,
          ...(memory && { past_orders: { since: memory.since } }),
        }),
        signal: AbortSignal.any([controller.signal, AbortSignal.timeout(45000)]),
      })
      if (!response.ok || !response.body) throw new Error()
      const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
      let buffer = ''
      let seq = 0
      let completed = false
      while (true) {
        const chunk = await reader.read()
        if (chunk.done) break
        buffer += chunk.value
        const lines = buffer.split('\n')
        buffer = lines.pop()!
        for (const line of lines) {
          if (!line.startsWith('data: ')) continue
          const e: Update = JSON.parse(line.slice(6))
          if (e.seq !== ++seq || e.request_id !== id) throw new Error()
          if (e.type === 'assistant_delta') {
            setEvents(old => [...old, e.text])
          }
          if (e.type === 'tool_started') {
            const label = e.label || e.name || 'Running tool'
            setEvents(old => [...old, label + '…'])
            if (e.name && e.elapsed_ms != null) {
              startMap.set(e.name, e.elapsed_ms)
            }
            liveTraces.push({
              name: e.name || label,
              outcome: 'running',
              ms: 0,
              running: true,
              seq: e.seq,
              started_ms: e.elapsed_ms,
              request_id: id,
              at: turnAt,
            })
            traceCallbackRef.current?.([...liveTraces], true)
          }
          if (e.type === 'tool_finished' || e.type === 'tool_failed') {
            setEvents(old => [...old, `${e.name} · ${e.outcome} · ${e.ms} ms`])
            const runningIdx = liveTraces.findIndex(item => item.running && item.name === e.name)
            const startedMs = startMap.get(e.name) ?? (e.elapsed_ms != null ? Math.max(0, e.elapsed_ms - e.ms) : undefined)
            const finished: TraceEntry = {
              name: e.name,
              outcome: e.outcome,
              ms: e.ms,
              seq: e.seq,
              elapsed_ms: e.elapsed_ms,
              started_ms: startedMs,
              request_id: id,
              at: turnAt,
            }
            if (runningIdx >= 0) {
              liveTraces[runningIdx] = finished
            } else {
              liveTraces.push(finished)
            }
            traceCallbackRef.current?.([...liveTraces], true)
          }
          if (e.type === 'error') setError(e.message)
          if (e.type === 'cart_updated') onCart(e.cart)
          if (e.type === 'order_status' || e.type === 'order_placed') {
            setReceipt(e.receipt)
            onOrderEvent?.(e.receipt.order_id, e.receipt.status)
          }
          if (e.type === 'turn_completed') completed = true
        }
      }
      if (!completed) throw new Error()
      const fresh = await load()
      setData(fresh)
      setSwitchOpen(Boolean(fresh.cart_switch))
      setPending(undefined)
      setEvents([])
      const fallbackTurn = [...fresh.history].reverse().find(h => h.tools.length)
      const fallbackTools = fallbackTurn
        ? fallbackTurn.tools.map(t => ({ ...t, request_id: fallbackTurn.request_id, at: fallbackTurn.at }))
        : []
      traceCallbackRef.current?.(liveTraces.length ? liveTraces : fallbackTools, false)
    } catch {
      // Keep existing history and the submitted text visible until recovery.
      setData(current => current ? { ...current, busy: true } : current)
      setEvents([])
      setError(controller.signal.aborted ? 'Stopped waiting for this turn. Checking conversation, cart and orders before retrying.' : 'Stream interrupted. Checking conversation, cart and orders before retrying.')
      traceCallbackRef.current?.(liveTraces, false)
    } finally {
      stop.current = null
      setBusy(false)
    }
  }

  const lastAssistantReply = (() => {
    const items = data?.history ?? []
    for (let i = items.length - 1; i >= 0; i--) {
      const text = items[i].replies.slice(1).join(' ').trim()
      if (text) return text
    }
    return undefined
  })()

  // Options stay with the reply that found them, whatever is asked afterwards.
  const cardsTurn = data?.cards.length ? data.cards_turn
    ?? [...data.history].reverse().find(item => item.tools.some(tool => tool.outcome === 'ok' && /^(search_restaurants|get_menu)$/.test(tool.name)))?.request_id
    : undefined
  const recommendations = !!data?.cards.length && (
    <ChoiceStrip onExpand={() => { follow.current = false }}>
      {data!.cards.map(({ restaurant, dish, orderable, eta }, i) => (
        <FoodCard
          key={dish.id}
          restaurant={restaurant}
          dish={dish}
          eta={eta}
          isMenuView
          compact
          index={i + 1}
          actions={
            <>
              <button
                type="button"
                className="btn-primary btn-compact"
                disabled={!orderable || busy || data?.busy}
                onClick={() => send('add option ' + (i + 1))}
              >
                {orderable ? 'Choose option ' + (i + 1) : 'Unavailable'}
              </button>
              <button
                type="button"
                className="btn-ghost btn-compact"
                disabled={busy || data?.busy}
                onClick={() => send('menu option ' + (i + 1))}
              >
                Menu {i + 1}
              </button>
            </>
          }
        />
      ))}
    </ChoiceStrip>
  )

  // A new chat keeps its introduction and ideas on screen until real content replaces them.
  const resting = Boolean(data) && !busy && !data?.busy && !pending && !events.length && !data?.cards.length && !review && !proposal && !chatOrderId
  const short = resting && data!.history.length <= 3

  return (
    <section
      id="genie-section"
      className={`genie-shell ${hidden ? 'is-hidden' : ''}`}
      aria-label="Genie chat"
      hidden={hidden}
    >
      <div className="genie-header">
        <div className="genie-header-top">
          <div className="genie-title-group">
            <GenieMascot size={30} active={busy} mood={busy ? 'thinking' : receipt?.status === 'PLACED' ? 'happy' : 'idle'} />
            <div className="genie-title-line">
              <h1 className="genie-heading">Genie</h1>
              <span className={`mode-dot-label ${aiStatus(data) === 'ready' ? 'is-ai' : ''}`}>
                <i aria-hidden="true" />
                <span>{AI_LABEL[aiStatus(data)]}</span>
              </span>
            </div>
          </div>
          <div className="genie-icon-actions">
            {!busy && (
              <button
                type="button"
                className="icon-btn icon-btn-sm"
                onClick={() => recover()}
                aria-label="Refresh conversation"
                title="Refresh conversation"
              >
                <RefreshCw aria-hidden size={15} />
              </button>
            )}
            {!busy && !!data?.history.length && (
              <button
                type="button"
                className="icon-btn icon-btn-sm"
                onClick={() => setDeleteOpen(true)}
                aria-label="Delete chat"
                title="Delete chat"
              >
                <Trash2 aria-hidden size={15} />
              </button>
            )}
          </div>
        </div>
        {headerControls && (
          <div className="genie-header-controls">
            {headerControls}
          </div>
        )}
      </div>
      {notice}
      <AiAssist data={data} busy={busy} lapsed={lapsed} onChange={() => void changeConsent()} />
      {deleteOpen && !hidden && <ConfirmDialog title="Delete chat" message="Delete this chat and its pending review? Your cart stays." confirmLabel="Delete chat" onCancel={() => setDeleteOpen(false)} onConfirm={() => { setDeleteOpen(false); void recover(true) }} />}
      {switchOpen && proposal && !hidden && <CartSwitchDialog
        from={proposal.from_restaurant} count={proposal.item_count}
        destination={`${switchItems} from ${proposal.to_restaurant}`}
        confirm={() => decideSwitch(true)}
        cancel={() => {
          setSwitchOpen(false)
          void decideSwitch(false).catch(() => void recover(false))
        }}
      />}

      <div className="conversation" ref={transcript} aria-live="polite">
        <div className="conversation-inner" ref={thread}>
          {!data?.history.length && !events.length && !pending && (
            <div className="chat-welcome">
              <GenieMascot size={68} mood="happy" framed />
              <p className="chat-welcome-eyebrow">You crave. Genie takes care.</p>
              <p className="chat-welcome-title">What are you craving today?</p>
              <p className="muted-copy chat-welcome-copy">
                Ask in English, Hindi or Hinglish. Genie checks listed allergens, respects your budget and waits for approval before any simulated order.
              </p>
              <div className="prompt-chips">
                {PROMPTS.map(prompt => (
                  <button
                    key={prompt.text}
                    type="button"
                    className="prompt-card"
                    disabled={!data || busy || data.busy}
                    onClick={() => void send(prompt.text)}
                  >
                    <div className="prompt-card-top">
                      <span className="prompt-tag">
                        <Sparkles aria-hidden size={11} />
                        <span>{prompt.tag}</span>
                      </span>
                      <ArrowUpRight aria-hidden size={14} className="prompt-arrow" />
                    </div>
                    <span className="prompt-text">{prompt.text}</span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {short && data!.history.length > 0 && (
            <div className="chat-intro">
              <GenieMascot size={52} mood="happy" framed />
              <p className="chat-welcome-eyebrow">You crave. Genie takes care.</p>
              <p className="muted-copy">Genie checks listed allergens, respects your budget and asks before any simulated order.</p>
            </div>
          )}

          {recommendations && !data.history.some(item => item.request_id === cardsTurn) && recommendations}

          {withTyped(data?.history ?? []).map(item => (
            <article key={item.request_id} id={`turn-${item.request_id}`} data-turn={item.request_id} data-order={item.order_id} tabIndex={-1} className="chat-turn">
              <div className="bubble-user-row">
                <span className="bubble bubble-user">{turnText(item)}</span>
                {item.user_text === null && item.withheld === 'unsaved' && item.typed && <small className="bubble-note">Shown on this page only. Not saved.</small>}
              </div>
              <div className="bubble-genie">
                <span className="bubble-avatar" aria-hidden="true">
                  <GenieMascot size={22} />
                </span>
                <div className="bubble-content">
                  <p className="bubble-text">{item.replies.slice(1).join(' ') || item.error || (item.pending ? data?.busy && data.history.at(-1)?.request_id === item.request_id ? 'Awaiting reply…' : 'Reply was not recorded.' : 'Completed.')}</p>
                  {!item.pending && !item.error && item.attempts && <p className="bubble-mode">{turnMode(item)}</p>}
                  {item.tools.length > 0 && (
                    <div className="bubble-tools">
                      {item.tools.map((call, i) => (
                        onInspectTrace ? (
                          <button
                            key={i}
                            type="button"
                            className={`tool-chip ${call.outcome === 'ok' ? 'is-ok' : 'is-error'}`}
                            onClick={onInspectTrace}
                            title="Inspect real MCP execution trace"
                          >
                            {call.name} · {call.outcome} · {call.ms} ms
                          </button>
                        ) : (
                          <span key={i} className={`tool-chip ${call.outcome === 'ok' ? 'is-ok' : 'is-error'}`}>
                            {call.name} · {call.outcome} · {call.ms} ms
                          </span>
                        )
                      ))}
                    </div>
                  )}
                </div>
              </div>
              {item.request_id === cardsTurn ? recommendations : !!item.cards?.length && (
                <ChoiceStrip earlier onExpand={() => { follow.current = false }}>
                  {item.cards.map(({ restaurant, dish, eta }) => (
                    <FoodCard key={dish.id} restaurant={restaurant} dish={dish} eta={eta} isMenuView compact />
                  ))}
                </ChoiceStrip>
              )}
            </article>
          ))}

          {!memory && onEnableMemory && !pending && data?.history.at(-1)?.clarification === 'memory' && (
            <div className="consent-card">
              <p>Genie can read your delivered orders to repeat them. This stays on until you turn it off in Memory, refresh or sign out.</p>
              <button type="button" className="btn-soft" disabled={busy || data.busy} onClick={() => {
                onEnableMemory()
                const last = withTyped(data.history).at(-1)
                setInput(last?.user_text ?? (last?.withheld === 'unsaved' && last.typed || ''))
                inputRef.current?.focus()
              }}>Turn on past-order memory</button>
            </div>
          )}

          {pending && !data?.history.some(item => item.request_id === pending.id) && (
            <div className="bubble-user-row" data-turn={pending.id}><span className="bubble bubble-user">{pending.text}{pending.unrecorded && <small className="muted-copy"> · Submission was not recorded</small>}</span></div>
          )}

          {events.length > 0 && (
            <div className="chat-streaming">
              <span className="stream-dot" aria-hidden="true" />
              <div className="stream-lines">
                {events.map((value, i) => (
                  <div key={i} className="stream-line">{value}</div>
                ))}
              </div>
            </div>
          )}
          {proposal && <div className="consent-card">
            <p>Cart from {proposal.from_restaurant} · {switchItems} from {proposal.to_restaurant}</p>
            {canSwitch ? <button type="button" className="btn-soft" disabled={busy || data?.busy} onClick={() => setSwitchOpen(true)}>Review cart switch</button>
              : <p>Your cart changed. Choose the dish again to review a new switch.</p>}
          </div>}

          {liveReceipt && (
            <article aria-label="Live simulated order" className={`receipt-card ${liveReceipt.status === 'CANCELLED' ? 'is-cancelled' : ''}`}>
              <div className="section-head">
                <h2 className="panel-heading">
                  {liveReceipt.status === 'CANCELLED' ? <Ban aria-hidden size={18} /> : <CheckCircle2 aria-hidden size={18} />}
                  <span>Simulation · {liveReceipt.status.replaceAll('_', ' ')}</span>
                </h2>
                <span className="muted-code" title={liveReceipt.order_id}>
                  Order ref. {liveReceipt.order_id.slice(0, 8)}&hellip;
                </span>
              </div>
              <OrderProgress order={liveReceipt} active={!hidden} />
              <Summary cart={liveReceipt.cart} />
              {!terminal && <p className="muted-copy">{currentTracking?.state === 'live' ? 'Live tracking connected' : currentTracking?.state === 'error' ? currentTracking.error || 'Live tracking disconnected.' : currentTracking?.state === 'reconnecting' ? 'Reconnecting to live tracking…' : currentTracking?.state === 'waiting' ? 'Live tracking is busy. It reconnects by itself.' : 'Connecting to live tracking…'}</p>}
              {!terminal && currentTracking?.state === 'error' && <button type="button" className="btn-soft btn-compact" onClick={onRefreshTracking}>Refresh tracking</button>}
            </article>
          )}
          {short && data!.history.length > 0 && (
            <div className="chat-ideas" role="group" aria-label="Try asking">
              {PROMPTS.map(prompt => (
                <button key={prompt.text} type="button" className="chat-idea" onClick={() => void send(prompt.text)}>{prompt.text}</button>
              ))}
            </div>
          )}

          {chatOrderId && !liveReceipt && <p className="muted-copy">{currentTracking?.state === 'error' ? currentTracking.error : 'Loading your simulated order status…'}</p>}

          {chatOrderId && (
            <div className="order-quick-actions">
              <button type="button" className="btn-soft btn-compact" disabled={busy || data?.busy} onClick={() => send('track ' + chatOrderId)}>
                <Truck aria-hidden size={14} />
                <span>Track order</span>
              </button>
              <button type="button" className="btn-danger-outline btn-compact" disabled={busy || data?.busy || liveReceipt?.status !== 'PLACED'} onClick={() => send('cancel ' + chatOrderId)}>
                Cancel order
              </button>
              {placed && <span className="muted-copy">{Math.max(0, Math.ceil((Date.parse(liveReceipt.placed_at) + 15000 - serverNow()) / 1000))}s estimated cancel window</span>}
            </div>
          )}

          {review && valid && (
            <article className="review-card">
              <div className="section-head">
                <h2 className="panel-heading">
                  <ShieldCheck aria-hidden size={18} />
                  <span>Review · approval {review.stage} of {review.quote.approvals_required}</span>
                </h2>
                <span className="badge badge-warn">Consent required</span>
              </div>
              <div className="approval-meter" aria-hidden="true">
                {Array.from({ length: review.quote.approvals_required }).map((_, idx) => (
                  <span key={idx} className={idx < review.stage ? 'is-active' : ''} />
                ))}
              </div>
              <Summary cart={review.quote.cart} />
              <p className="review-dest">
                <MapPin aria-hidden size={14} />
                <span>{review.quote.destination.address_text ?? 'Simulated destination'} · {review.quote.destination.city}</span>
              </p>
              <p className="muted-copy tabular">Expires {new Date(review.quote.expires_at).toLocaleTimeString()}</p>
              <div className="review-actions">
                <button type="button" className="btn-primary" disabled={busy} onClick={() => send('yes')}>
                  {review.stage === 2 ? 'Confirm again' : 'Confirm simulation'} · {formatRupees(review.quote.cart.total_paise)}
                </button>
                <button type="button" className="btn-soft" disabled={busy} onClick={() => send('no')}>Dismiss</button>
              </div>
            </article>
          )}

          {review && cart && !valid && (
            <p className="inline-warn">Request a fresh review before confirming.</p>
          )}
        </div>
      </div>

      <div className="composer-dock">
        {away && <button type="button" className="jump-latest" onClick={jumpToLatest}>
          <ArrowDown aria-hidden size={14} /><span>Jump to latest</span>{unseen && <span className="jump-new">New</span>}
        </button>}
        <div className="composer-inner">
          {data?.active_budget_paise != null && <p className="muted-copy tabular">Genie request limit {formatRupees(data.active_budget_paise)} · saved profile and cart limits also apply.</p>}
          {switchNotice && <p className="muted-copy" role="status">{switchNotice}</p>}
          {error && (
            <p className="inline-alert" role="alert">
              <AlertCircle aria-hidden size={15} />
              <span>{error}</span>
            </p>
          )}
          {data?.busy && <p className="muted-copy">Turn in progress. Refresh shortly.</p>}

          <fieldset disabled={data?.busy || !data} className="genie-fieldset">
            <form className="composer" onSubmit={e => { e.preventDefault(); void send(input) }}>
              <input
                ref={inputRef}
                disabled={busy}
                value={input}
                onChange={e => setInput(e.target.value)}
                aria-label="Message Genie"
                placeholder="Ask Genie…"
                maxLength={350}
                autoComplete="off"
                required
              />
              <div className="composer-end">
                <VoiceControls
                  draft={input}
                  onTranscript={setInput}
                  lastReply={lastAssistantReply}
                  disabled={hidden || busy || data?.busy || !data}
                  onStatus={setVoiceStatus}
                />
                {busy ? (
                  <button type="button" className="btn-soft send-btn" onClick={() => stop.current?.abort()}>
                    <Square aria-hidden size={14} />
                    <span>Stop</span>
                  </button>
                ) : (
                  <button type="submit" className="btn-primary send-btn" aria-label="Send">
                    <Send aria-hidden size={15} />
                    <span className="hide-xs">Send</span>
                  </button>
                )}
              </div>
            </form>
          </fieldset>

          <div className="composer-meta-row">
            <p className={`composer-privacy ${voiceStatus ? 'is-status' : ''}`} aria-live="polite">
              <ShieldCheck aria-hidden size={12} />
              {voiceStatus ? (
                <span>{voiceStatus}</span>
              ) : (
                <>
                  <span className="hide-xs">Keep personal details &amp; secrets out of chat. Voice fills draft only.</span>
                  <span className="show-xs">Draft voice · No secrets</span>
                </>
              )}
            </p>
            {!!cart?.lines.length && !busy && (
              <button type="button" className="review-pill-btn" onClick={() => send('preview')}>
                Review with Genie
              </button>
            )}
          </div>
        </div>
      </div>
    </section>
  )
}
