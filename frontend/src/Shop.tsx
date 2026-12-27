import { useCallback, useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import {
  Activity,
  AlertCircle,
  ArrowLeft,
  History,
  MapPin,
  MessagesSquare,
  RefreshCw,
  Search,
  ShoppingBag,
  Sparkles,
  Store,
  Trash2,
  Truck,
  User,
  Users,
  Wallet,
  Workflow,
  X,
} from 'lucide-react'
import {
  account,
  AccountError,
  dietName,
  formatEta,
  formatLimit,
  formatRupees,
  type Address,
  type Cart,
  type CheckoutResult,
  type Dish,
  type Restaurant,
  type OrderReceipt,
  type Page,
  type Preview,
  type TraceEntry,
} from './api'
import type { Session } from './Account'
import { useCartQueue } from './cartQueue'
import { Drawer } from './components/Drawer'
import { AllergyNotice } from './components/Allergens'
import { CartSwitchDialog } from './components/CartSwitchDialog'
import { CheckoutReview, type Checkout } from './components/CheckoutReview'
import { DeliverySheet, ensurePlace, placeName } from './components/DeliveryPlace'
import { FoodCard } from './components/FoodCard'
import { FoodPhoto } from './components/FoodPhoto'
import { OrderTracker, type TrackingStatus } from './components/OrderTracker'
import { PreferenceMemory, type PastOrderMemory } from './components/PreferenceMemory'
import { CartSkeleton, CatalogSkeleton } from './components/Skeletons'
import { TracePanel } from './components/TracePanel'
import { GroupOrder } from './GroupOrder'
import { Genie, turnText, type HistoryRecord } from './Genie'

export type { Cart, Page, Preview }
export type ViewId = 'chat' | 'catalog' | 'group' | 'orders' | 'memory' | 'account'

const TERMINAL_ORDER = new Set(['DELIVERED', 'CANCELLED'])

function isDesktopViewport() {
  return typeof window !== 'undefined' && window.matchMedia('(min-width: 68rem)').matches
}

function viewFromHash(): ViewId {
  const hash = window.location.hash.slice(1)
  if (hash.startsWith('group=')) return 'group'
  return hash === 'catalog' || hash === 'group' || hash === 'orders' || hash === 'memory' || hash === 'account' ? hash : 'chat'
}

const CATALOG_TEXT: Record<string, string> = {
  allergen_unknown: 'Our menus can’t confirm an allergy in your profile. Clarify it in Account to see dishes you can order.',
  eta_unknown: 'Choose a delivery address first, then search again.',
}

/** Says what happened and what to do next. The server's code decides, never a guess. */
function catalogFailure(error: unknown) {
  if (!(error instanceof AccountError)) return 'The menus didn’t load. Check your connection, then try again.'
  if (error.status === 401) return 'Your session ended. Sign in again to see the menus.'
  if (error.status === 429) return 'Too many searches at once. Wait a moment, then try again.'
  return CATALOG_TEXT[error.code ?? ''] ?? (error.code ? error.message : 'The menus aren’t available right now. Try again in a minute.')
}

function warning(error: unknown) {
  if (error instanceof AccountError) {
    return error.status === 401 ? 'Sign in again to continue.' : error.message
  }
  return 'The connection dropped. Refresh your cart to see whether the change was made.'
}

const BLOCKER_TEXT: Record<string, string> = {
  cart_changed: 'Your cart changed. Refresh it to see the latest.',
  destination_missing: 'Choose where to deliver.',
  eta_unknown: 'This address is outside the delivery area. Choose another one.',
  over_budget: 'This is over your budget. Remove something, or tell Genie a new budget, like “budget 500”.',
  too_late: 'This won’t arrive within the time you asked for. Choose a closer restaurant, or tell Genie a longer time.',
  closed: 'This restaurant is closed now. Clear the cart and choose one that’s open.',
  city_conflict: 'The restaurant and address are in different cities. Choose both in your profile city.',
  diet_conflict: 'Remove the dishes that don’t fit your diet.',
  allergen_conflict: 'Remove the dishes that list something you avoid.',
  allergen_unknown: 'Clarify your allergy in Account. Our menus can’t confirm it, so this cart can’t be ordered.',
  metadata_unknown: 'Remove the dishes with missing allergen details.',
}

const LINE_TEXT: Record<string, string> = {
  diet_conflict: 'Doesn’t fit your diet',
  allergen_conflict: 'Lists something you avoid',
  allergen_unknown: 'Can’t be checked against your allergy',
  metadata_unknown: 'Allergen details are missing',
}

function BudgetMeter({ totalPaise, capPaise, profileBudget }: { totalPaise: number; capPaise: number | null; profileBudget: number | null }) {
  if (capPaise == null) return null
  const ratio = capPaise > 0 ? totalPaise / capPaise : 0
  const pct = Math.min(100, Math.round(ratio * 100))
  const state = ratio > 1 ? 'over' : ratio >= 0.85 ? 'near' : 'ok'
  const remainingPaise = capPaise - totalPaise
  return (
    <div className={`budget-box budget-${state}`}>
      <div className="budget-row">
        <span className="budget-label">
          <Wallet aria-hidden size={14} />
          <span>Budget</span>
        </span>
        <span className="tabular budget-numbers">
          {formatRupees(totalPaise)} of {formatRupees(Math.ceil(capPaise / 100) * 100)}
        </span>
      </div>
      <div
        className="budget-track"
        role="progressbar"
        aria-label="Cart budget usage"
        aria-valuemin={0}
        aria-valuemax={capPaise}
        aria-valuenow={Math.min(capPaise, totalPaise)}
      >
        <span style={{ width: `${pct}%` }} />
      </div>
      <p className="budget-caption tabular">
        {state === 'over'
          ? `Over budget by ${formatRupees(Math.ceil(-remainingPaise / 100) * 100)}`
          : state === 'near'
            ? `${formatRupees(Math.floor(remainingPaise / 100) * 100)} left`
            : `${formatRupees(Math.floor(remainingPaise / 100) * 100)} left`}
      </p>
      {profileBudget != null && profileBudget * 100 !== capPaise && <p className="muted-copy">You asked Genie for {formatLimit(capPaise)}. Your profile budget is {formatRupees(profileBudget * 100)}.</p>}
    </div>
  )
}

function SidebarNav({
  activeView,
  activeOrdersCount,
  history,
  ai,
  profileSummary,
  onNavigate,
}: {
  activeView: ViewId
  activeOrdersCount: number
  history: HistoryRecord[]
  ai: boolean
  profileSummary: string
  onNavigate: (view: ViewId) => void
}) {
  const links: { id: ViewId; label: string; icon: ReactNode; badge?: number }[] = [
    { id: 'chat', label: 'Genie chat', icon: <MessagesSquare aria-hidden size={16} /> },
    { id: 'catalog', label: 'Catalog', icon: <Store aria-hidden size={16} /> },
    { id: 'group', label: 'Group order', icon: <Users aria-hidden size={16} /> },
    { id: 'orders', label: 'Orders', icon: <Truck aria-hidden size={16} />, badge: activeOrdersCount || undefined },
    { id: 'memory', label: 'Memory', icon: <Sparkles aria-hidden size={16} /> },
    { id: 'account', label: 'Account & profile', icon: <User aria-hidden size={16} /> },
  ]
  return (
    <div className="sidebar-inner">
      <div className="sidebar-section">
        <ul className="nav-list">
          {links.map(link => {
            const active = activeView === link.id
            return (
              <li key={link.id}>
                <button
                  type="button"
                  className={`nav-item ${active ? 'is-active' : ''}`}
                  aria-current={active ? 'page' : undefined}
                  onClick={() => onNavigate(link.id)}
                >
                  {link.icon}
                  <span className="nav-label">{link.label}</span>
                  {link.badge != null && (
                    <span className="nav-badge tabular" aria-label={`${link.badge} active`}>{link.badge}</span>
                  )}
                </button>
              </li>
            )
          })}
        </ul>
      </div>

      {activeView === 'chat' && history.length > 0 && (
        <div className="sidebar-section sidebar-history">
          <div className="section-head">
            <h2 className="sidebar-heading">
              <History aria-hidden size={13} />
              <span>Recent messages</span>
            </h2>
            <span className="sidebar-mode-note">{ai ? 'AI on' : 'Local'}</span>
          </div>
          <ul className="history-list">
            {[...history].reverse().slice(0, 6).map(item => (
              <li key={item.request_id}>
                <button
                  type="button"
                  className="history-item"
                  onClick={() => {
                    const turn = document.getElementById(`turn-${item.request_id}`)
                    turn?.scrollIntoView({ block: 'start', behavior: 'auto' })
                    turn?.focus({ preventScroll: true })
                  }}
                >
                  <div className="history-item-top">
                    <strong className="history-intent">{turnText(item)}</strong>
                    {item.tools.length > 0 && (
                      <span className="muted-code">{item.tools.length}</span>
                    )}
                  </div>
                  <p className="history-snippet">
                    {(item.replies.slice(1).join(' ') || item.error || 'Done').slice(0, 56)}
                  </p>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="sidebar-footer">
        <button type="button" className="profile-chip" onClick={() => onNavigate('account')}>
          <MapPin aria-hidden size={13} />
          <span>{profileSummary}</span>
        </button>
      </div>
    </div>
  )
}

export function Shop({
  session,
  accountPanel,
}: {
  session: Session
  accountPanel: ReactNode
}) {
  const { token, profile } = session
  const [activeView, setActiveView] = useState<ViewId>(viewFromHash)
  const [desktop, setDesktop] = useState(isDesktopViewport)
  const centerRef = useRef<HTMLDivElement>(null)
  const [page, setPage] = useState<Page>()
  const [cart, setCart] = useState<Cart>()
  const [switchChoice, setSwitchChoice] = useState<{ cart: Cart; dish: Dish; restaurant: Restaurant }>()
  const [addresses, setAddresses] = useState<Address[]>([])
  const [checkout, setCheckout] = useState<Checkout>()
  const [placeOpen, setPlaceOpen] = useState(false)
  const [placeVersion, setPlaceVersion] = useState(0)
  const [query, setQuery] = useState('')
  const [availability, setAvailability] = useState<'all' | 'open' | 'closed'>('open')
  const availabilityRef = useRef(availability)
  const workRef = useRef(false)
  const browseRef = useRef(false)
  const [timeLabel, setTimeLabel] = useState('')
  const [closingNotes, setClosingNotes] = useState<Record<string, string>>({})
  const [error, setError] = useState('')
  const [addressError, setAddressError] = useState('')
  const [busy, setBusy] = useState(false)
  const [browsing, setBrowsing] = useState(false)
  const [initialLoading, setInitialLoading] = useState(true)
  const [cartLoading, setCartLoading] = useState(true)
  const [cartLoadFailed, setCartLoadFailed] = useState(false)
  const cartGeneration = useRef(0)
  const startedPlace = useRef<number | undefined>(undefined)
  const [menuReload, setMenuReload] = useState(0)
  const [catalogLoading, setCatalogLoading] = useState(true)
  // Browsing is allowed with an unclear allergy. The server marks every dish as not orderable.
  const viewOnly = profile.unknown_allergens.length > 0
  const [catalogError, setCatalogError] = useState('')
  const [reload, setReload] = useState(0)
  const [traceEntries, setTraceEntries] = useState<TraceEntry[]>([])
  const [traceLive, setTraceLive] = useState(false)
  const [history, setHistory] = useState<HistoryRecord[]>([])
  const [aiMode, setAiMode] = useState(false)
  const [orders, setOrders] = useState<OrderReceipt[]>([])
  const [ordersRefresh, setOrdersRefresh] = useState(0)
  const [activeOrderId, setActiveOrderId] = useState<string | undefined>()
  const [chatOrderId, setChatOrderId] = useState<string | undefined>()
  const [memory, setMemory] = useState<PastOrderMemory>()
  const [tracking, setTracking] = useState<TrackingStatus>()

  // Independently collapsible right panels on desktop & separate drawers on mobile
  const [cartOpen, setCartOpen] = useState(false)
  const [traceOpen, setTraceOpen] = useState(false)
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false)
  const [traceDrawerOpen, setTraceDrawerOpen] = useState(false)
  const prevCartCountRef = useRef<number | null>(null)
  // Orders, Memory and Account stay free of the rail. Their cart opens as a drawer on request.
  const cartInRail = desktop && (activeView === 'chat' || activeView === 'catalog')

  useEffect(() => {
    const media = window.matchMedia('(min-width: 68rem)')
    function changed() {
      setDesktop(media.matches)
      setCartDrawerOpen(false)
      setTraceDrawerOpen(false)
    }
    media.addEventListener('change', changed)
    return () => media.removeEventListener('change', changed)
  }, [])

  useEffect(() => {
    function update() {
      setActiveView(viewFromHash())
      setCartDrawerOpen(false)
      setTraceDrawerOpen(false)
    }
    window.addEventListener('hashchange', update)
    window.addEventListener('popstate', update)
    return () => { window.removeEventListener('hashchange', update); window.removeEventListener('popstate', update) }
  }, [])

  useLayoutEffect(() => {
    centerRef.current?.scrollTo({ top: 0, behavior: 'instant' })
    window.scrollTo({ top: 0, behavior: 'instant' })
  }, [activeView])

  /** Nobody should have to set up an address before seeing delivery times. Tried once per profile. */
  async function startWithPlace(known: Address[]) {
    if (startedPlace.current === profile.version) return
    startedPlace.current = profile.version
    try {
      setAddresses(await ensurePlace(token, profile.city, known))
      setPlaceVersion(n => n + 1)
      refresh()
      setMenuReload(n => n + 1)
    } catch { /* The address button still offers every choice. */ }
  }

  const refresh = () => {
    setCartLoading(true)
    setReload(n => n + 1)
  }

  useEffect(() => {
    let active = true
    const generation = cartGeneration.current
    setCartLoading(true)
    setCartLoadFailed(false)
    setCheckout(undefined)
    setError('')
    const load = async () => {
      try {
        const [current, savedAddresses] = await Promise.all([
          account<Cart>('/cart', 'GET', token),
          account<Address[]>('/addresses', 'GET', token).catch(() => null),
        ])
        if (active) {
          if (generation === cartGeneration.current) {
            setCart(current)
            prevCartCountRef.current = current.lines.reduce((sum, line) => sum + line.quantity, 0)
          }
          if (!savedAddresses) setAddressError('We couldn’t load your delivery addresses. Refresh the cart to try again.')
          else {
            setAddresses(savedAddresses); setAddressError('')
            if (!savedAddresses.some(item => item.city === profile.city && item.is_default)) void startWithPlace(savedAddresses)
          }
        }
      } catch (e) {
        if (active) { setError(warning(e)); setCartLoadFailed(true) }
      } finally {
        if (active) {
          setCartLoading(false)
          setInitialLoading(false)
        }
      }
    }
    void load()
    return () => { active = false }
  }, [token, reload, profile.version])

  useEffect(() => {
    let active = true
    setCatalogLoading(true)
    setCatalogError('')
    account<Page>(`/restaurants?availability=${availabilityRef.current}${viewOnly ? '&view_only=true' : ''}`, 'GET', token).then(restaurants => {
      if (!active) return
      setPage(restaurants); setQuery(''); setSearched(''); setTimeLabel(''); setClosingNotes({})
    }).catch(failure => { if (active) setCatalogError(catalogFailure(failure)) })
      .finally(() => { if (active) setCatalogLoading(false) })
    return () => { active = false }
  }, [token, profile.version, viewOnly, menuReload])

  const run = useCallback(async (work: () => Promise<void>, keepCheckout = false) => {
    if (workRef.current) return
    workRef.current = true
    setBusy(true)
    setError('')
    if (!keepCheckout) setCheckout(undefined)
    try {
      await work()
    } catch (e) {
      setError(warning(e))
    } finally {
      workRef.current = false
      setBusy(false)
    }
  }, [])

  /** Looking through menus never holds up the cart, and the cart never holds up the menus. */
  async function runBrowse(work: () => Promise<void>) {
    if (browseRef.current) return
    browseRef.current = true
    setBrowsing(true)
    try {
      await work()
    } catch (failure) {
      setCatalogError(catalogFailure(failure))
    } finally {
      browseRef.current = false
      setBrowsing(false)
    }
  }

  const [searched, setSearched] = useState('')

  function browse(menu?: string, offset = 0, text = '') {
    void runBrowse(async () => {
      const args = new URLSearchParams({ query: text, offset: String(offset), availability: availabilityRef.current })
      if (viewOnly) args.set('view_only', 'true')
      const path = menu ? '/' + menu + '/menu' : ''
      let data: Page
      try { data = await account<Page>(`/restaurants${path}?${args}`, 'GET', token) }
      catch (failure) { setCatalogError(catalogFailure(failure)); return }
      setPage(data)
      setSearched(text.trim())
      setCatalogError('')
      setQuery(text)
      setTimeLabel('')
      setClosingNotes({})
      centerRef.current?.scrollTo({ top: 0, behavior: 'auto' })
      window.scrollTo({ top: 0, behavior: 'auto' })
    })
  }

  function suggestNow() {
    void runBrowse(async () => {
      const data = await account<{ meal_period: string; local_time_iso: string; recommendations: { match: Page['matches'][number]; closing_soon: boolean; minutes_until_close: number | null }[] }>('/recommendations/now', 'GET', token)
      setPage({ matches: data.recommendations.map(item => item.match), restaurant: null, next_offset: null })
      setCatalogError('')
      availabilityRef.current = 'open'
      setAvailability('open')
      setQuery('')
      setClosingNotes(Object.fromEntries(data.recommendations.filter(item => item.closing_soon).map(item => [item.match.dish.id, item.minutes_until_close == null ? 'Closing soon' : `Closes in ${item.minutes_until_close} min`])))
      setTimeLabel(`Good for ${data.meal_period === 'evening_snack' ? 'an evening snack' : data.meal_period.replaceAll('_', ' ')} (${new Date(data.local_time_iso).toLocaleTimeString('en-IN', { timeZone: 'Asia/Kolkata', hour: 'numeric', minute: '2-digit' })})`)
    })
  }

  function applyCartUpdate(nextCart: Cart, autoReveal = false) {
    cartGeneration.current++
    setCartLoadFailed(false)
    const nextCount = nextCart.lines.reduce((sum, line) => sum + line.quantity, 0)
    const prevCount = prevCartCountRef.current ?? 0
    prevCartCountRef.current = nextCount
    setCart(current => current?.cart_id === nextCart.cart_id && current.version > nextCart.version ? current : nextCart)
    setCheckout(undefined)
    if (autoReveal && nextCount > prevCount && desktop) {
      setCartOpen(true)
    }
  }

  const { shown, waiting, change } = useCartQueue({
    token, cart,
    onSaved: applyCartUpdate,
    onFailed: (failure, stale) => {
      setError(warning(failure))
      // What was shown early has just been taken back, so the reason must be in view.
      revealCart()
      if (stale) void account<Cart>('/cart', 'GET', token).then(applyCartUpdate, () => setCartLoadFailed(true))
    },
  })
  const saving = waiting.length > 0

  function edit(next: Parameters<typeof change>[0]) {
    if (!cart || cartLoading || workRef.current) return
    setError('')
    setCheckout(undefined)
    change(next)
  }

  function addDish(dish: Dish, restaurant: Restaurant) {
    if (!shown || cartLoading) return
    if (shown.restaurant && shown.lines.length && shown.restaurant.id !== restaurant.id) {
      setSwitchChoice({ cart: shown, dish, restaurant })
    } else {
      edit({ kind: 'add', dish, restaurant })
      if (desktop) setCartOpen(true)
    }
  }

  function switchCart() {
    if (!switchChoice) return
    edit({ kind: 'switch', dish: switchChoice.dish, restaurant: switchChoice.restaurant, seen: switchChoice.cart })
    setSwitchChoice(undefined)
    revealCart()
  }

  function revealCart() {
    if (cartInRail) setCartOpen(true)
    else setCartDrawerOpen(true)
  }

  function previewOrder() {
    if (!cart || saving) return
    void run(async () => {
      const quote = await account<Preview>('/orders/preview', 'POST', token,
        { expected_version: cart.version, idempotency_key: crypto.randomUUID() })
      applyCartUpdate(quote.cart, false)
      setCheckout({ quote, key: crypto.randomUUID() })
    })
  }

  /** Each call is one deliberate approval. The server owns totals, stages and expiry. */
  function approveCheckout() {
    if (!checkout) return
    const { quote, key, challenge } = checkout
    void run(async () => {
      let result: CheckoutResult
      try {
        result = await account<CheckoutResult>('/orders/confirm', 'POST', token, {
          confirmation_id: quote.confirmation_id, idempotency_key: key,
          ...(challenge && { second_challenge: challenge }),
        })
      } catch (failure) {
        if (failure instanceof AccountError && failure.status < 500) {
          // The server refused before placing anything. Only a stale review needs replacing.
          if (failure.status === 409) {
            setCheckout(undefined)
            applyCartUpdate(await account<Cart>('/cart', 'GET', token))
            setOrdersRefresh(n => n + 1)
          }
          throw failure
        }
        setCheckout({ ...checkout, uncertain: true })
        return
      }
      if (result.status === 'second_approval_required') {
        setCheckout({ quote, key, challenge: result.second_challenge })
        return
      }
      setCheckout(undefined)
      setCartOpen(false)
      showOrder(result.receipt.order_id)
      refresh()
    }, true)
  }

  function showOrder(orderId: string) {
    handleOrderEvent(orderId)
    navigateTo('orders')
  }

  /** Prices stay the same, but delivery times and any open review depend on the address. */
  function placeChanged() {
    setPlaceVersion(n => n + 1)
    refresh()
    browse(page?.restaurant?.id, 0, query)
  }

  function navigateTo(view: ViewId) {
    setCartDrawerOpen(false)
    setTraceDrawerOpen(false)
    setActiveView(view)
    if (view !== activeView) window.history.pushState(null, '', `#${view}`)
  }

  function toggleCartPanel() {
    if (cartInRail) {
      setCartOpen(open => !open)
    } else {
      setCartDrawerOpen(true)
    }
  }

  function toggleTracePanel() {
    if (desktop) {
      setTraceOpen(open => !open)
    } else {
      setTraceDrawerOpen(true)
    }
  }

  function openTraceInspector() {
    if (desktop) {
      setTraceOpen(true)
    } else {
      setTraceDrawerOpen(true)
    }
  }

  const handleTrace = useCallback((entries: TraceEntry[], live: boolean) => {
    setTraceEntries(entries)
    setTraceLive(live)
  }, [])

  const handleHistory = useCallback((items: HistoryRecord[], ai: boolean) => {
    setHistory(items)
    setAiMode(ai)
  }, [])

  const handleOrderEvent = useCallback((orderId: string) => {
    setActiveOrderId(orderId)
    setOrdersRefresh(n => n + 1)
  }, [])

  const menu = page?.restaurant
  const itemCount = shown?.lines.reduce((sum, line) => sum + line.quantity, 0) ?? 0
  const activeOrdersCount = orders.filter(order => !TERMINAL_ORDER.has(order.status)).length
  const profileSummary = `${profile.city} · ${dietName(profile.diet)}${profile.budget ? ' · ₹' + profile.budget : ''}`
  const place = addresses.find(item => item.city === profile.city && item.is_default)
  // A quantity keeps the delivery time. Another dish may take longer, and only the server knows.
  const dishesChanging = waiting.some(item => item.kind !== 'set')
  const previewBlockers = cart && !saving ? [...new Set([
    ...cart.blockers,
    ...(cartLoadFailed ? ['cart_changed'] : []),
    ...(cart.lines.length > 0 && cart.eta?.total_minutes == null && !cart.blockers.includes('destination_missing') ? ['eta_unknown'] : []),
  ])] : []

  // Reviews and other pages use the saved cart only, never one that is still being changed.
  const settledCart = saving ? undefined : cart

  const traceTotalMs = traceEntries.reduce((sum, item) => sum + (item.running ? 0 : item.ms || 0), 0)

  const showDesktopCart = cartInRail && cartOpen
  const showDesktopTrace = activeView === 'chat' && traceOpen
  const showDesktopRightRail = showDesktopCart || showDesktopTrace

  function renderCartButton(ariaLabel = 'Toggle cart') {
    const isExpanded = cartInRail ? cartOpen : cartDrawerOpen
    return (
      <button
        type="button"
        className={`summary-pill ${itemCount > 0 ? 'has-items' : ''} ${isExpanded ? 'is-open' : ''}`}
        aria-expanded={isExpanded}
        aria-label={ariaLabel}
        onClick={toggleCartPanel}
      >
        <ShoppingBag aria-hidden size={14} />
        <span className="tabular">
          {itemCount > 0
            ? `Cart · ${itemCount} · ${formatRupees(shown?.total_paise ?? 0)}`
            : 'Cart'}
        </span>
      </button>
    )
  }

  /** The same control everywhere, so there is one way to see or change where food goes. */
  function renderPlaceButton() {
    const label = place ? placeName(place) : cartLoading ? 'Loading address…' : 'Choose delivery address'
    return (
      <button type="button" className={`summary-pill place-pill ${place?.deliverable === false ? 'has-error' : ''}`}
        aria-haspopup="dialog" aria-label={place ? `Deliver to ${label}. Change address` : label} title={label} onClick={() => setPlaceOpen(true)}>
        <MapPin aria-hidden size={14} />
        <span>{label}</span>
      </button>
    )
  }

  function renderTraceButton() {
    const isExpanded = desktop ? traceOpen : traceDrawerOpen
    return (
      <button
        type="button"
        className={`summary-pill trace-pill ${traceLive ? 'is-live' : traceEntries.length > 0 ? 'has-trace' : ''} ${isExpanded ? 'is-open' : ''}`}
        aria-expanded={isExpanded}
        aria-label="Toggle MCP trace inspector"
        title="See each MCP tool Genie used"
        onClick={toggleTracePanel}
      >
        {traceLive ? <Activity aria-hidden size={14} /> : <Workflow aria-hidden size={14} />}
        <span className="tabular">
          {traceLive ? 'Working…' : traceEntries.length ? `${traceEntries.length} step${traceEntries.length === 1 ? '' : 's'}` : 'Steps'}
          {!traceLive && traceEntries.length > 0 && <span className="hide-xs"> · {traceTotalMs} ms</span>}
        </span>
      </button>
    )
  }

  function renderCartContent(inDrawer = false) {
    return (
      <div className="cart-panel">
        <div className="section-head">
          {inDrawer ? (
            <span className="muted-copy tabular">
              {itemCount > 0 ? `${itemCount} item${itemCount === 1 ? '' : 's'} in your cart` : 'Nothing here yet'}
            </span>
          ) : (
            <h2 className="panel-heading">
              <ShoppingBag aria-hidden size={16} />
              <span>Cart</span>
              {itemCount > 0 && <span className="count-pill tabular">{itemCount}</span>}
            </h2>
          )}
          <div className="panel-head-right">
            <button
              type="button"
              className="icon-btn icon-btn-sm"
              onClick={refresh}
              disabled={busy || saving || cartLoading}
              aria-label="Refresh cart"
              title="Refresh cart"
            >
              <RefreshCw aria-hidden size={14} className={busy || saving ? 'spin' : ''} />
            </button>
            {!inDrawer && (
              <button
                type="button"
                className="icon-btn icon-btn-sm"
                onClick={() => setCartOpen(false)}
                aria-label="Collapse cart"
                title="Collapse cart"
              >
                <X aria-hidden size={15} />
              </button>
            )}
          </div>
        </div>

        {shown?.restaurant && <p className="cart-restaurant"><strong>{shown.restaurant.name}</strong></p>}
        <BudgetMeter totalPaise={shown?.total_paise ?? 0} capPaise={shown?.constraints ? shown.constraints.max_total_paise : profile.budget != null ? profile.budget * 100 : null} profileBudget={profile.budget} />

        {error && (
          <p className="inline-alert" aria-live="assertive">
            <AlertCircle aria-hidden size={15} />
            <span>{error}</span>
          </p>
        )}
        {addressError && <p className="inline-alert" role="alert">{addressError}</p>}

        {initialLoading && !cart && <CartSkeleton />}

        {cartLoading && cart && <p className="muted-copy" role="status">Updating your cart…</p>}
        <fieldset disabled={busy || cartLoading} aria-busy={saving} className="cart-fieldset">
          {shown?.lines.length === 0 && (
            <div className="empty-state cart-empty">
              <span className="empty-icon empty-icon-sm" aria-hidden="true">
                <ShoppingBag size={18} />
              </span>
              <p>Your cart is empty.</p>
              <div className="empty-actions">
                <button
                  type="button"
                  className="btn-soft btn-compact"
                  onClick={() => {
                    setCartDrawerOpen(false)
                    navigateTo('catalog')
                  }}
                >
                  Browse menus
                </button>
                {activeView !== 'chat' && (
                  <button
                    type="button"
                    className="btn-ghost btn-compact"
                    onClick={() => {
                      setCartDrawerOpen(false)
                      navigateTo('chat')
                    }}
                  >
                    Ask Genie
                  </button>
                )}
              </div>
            </div>
          )}

          {shown?.lines.map(({ dish, quantity, subtotal_paise, blockers }) => (
            <article key={dish.id} className="cart-line">
              <div className="cart-line-top">
                <div className="cart-line-photo"><FoodPhoto dishName={dish.name} compact /></div>
                <div>
                  <h3 className="cart-line-title">{dish.name}</h3>
                  <p className="muted-copy tabular">
                    {quantity} × ₹{dish.price} = {formatRupees(subtotal_paise)}
                  </p>
                </div>
              </div>
              {blockers.length > 0 && (
                <p className="inline-warn">{[...new Set(blockers.map(code => LINE_TEXT[code] ?? 'Can’t be ordered right now'))].join('. ')}</p>
              )}
              <div className="cart-line-controls">
                <div className="qty-stepper">
                  <button
                    type="button"
                    className="stepper-btn"
                    aria-label={'Decrease ' + dish.name}
                    disabled={quantity <= 1}
                    onClick={() => edit({ kind: 'set', id: dish.id, quantity: quantity - 1 })}
                  >
                    −
                  </button>
                  <span className="tabular qty-value">{quantity}</span>
                  <button
                    type="button"
                    className="stepper-btn"
                    aria-label={'Increase ' + dish.name}
                    disabled={quantity >= 99}
                    onClick={() => edit({ kind: 'set', id: dish.id, quantity: quantity + 1 })}
                  >
                    +
                  </button>
                </div>
                <button
                  type="button"
                  className="btn-ghost remove-btn"
                  onClick={() => edit({ kind: 'remove', id: dish.id })}
                >
                  Remove
                </button>
              </div>
            </article>
          ))}

          {shown && (
            <div className="cart-footer">
              {shown.lines.length > 0 && <>
              <div className="cart-total-row">
                  <strong>Total {formatRupees(shown.total_paise)}</strong>
                <span className="muted-copy tabular">{dishesChanging ? 'Checking the delivery time…' : formatEta(shown.eta)}</span>
              </div>
              <p className="muted-copy tabular">Items {formatRupees(shown.total_paise - (shown.additional_fees_paise ?? 0))} · Fees {formatRupees(shown.additional_fees_paise ?? 0)} (simulated)</p>
              </>}

              <div className="cart-place">
                {renderPlaceButton()}
                {place && <span className="muted-copy">{place.source === 'user' ? 'Estimated from the spot you saved' : 'Not your real address. Tap it to change.'}</span>}
              </div>
              {previewBlockers.length > 0 && <div className="inline-warn" id={inDrawer ? 'drawer-preview-blockers' : 'rail-preview-blockers'} role="status">
                <strong>Before you can order</strong>
                <ul>{previewBlockers.map(code => <li key={code}>{BLOCKER_TEXT[code] ?? 'Refresh the cart to see what changed.'}</li>)}</ul>
              </div>}

              {shown.lines.length > 0 && <div className="cart-actions">
                <button
                  type="button"
                  className={checkout ? 'btn-soft' : 'btn-primary'}
                  disabled={saving || previewBlockers.length > 0}
                  aria-describedby={previewBlockers.length ? inDrawer ? 'drawer-preview-blockers' : 'rail-preview-blockers' : undefined}
                  onClick={previewOrder}
                >
                  Review order
                </button>
                <button type="button" className="btn-ghost" onClick={() => edit({ kind: 'clear' })}>
                  <Trash2 aria-hidden size={14} />
                  <span>Clear cart</span>
                </button>
              </div>}
            </div>
          )}
        </fieldset>

        {checkout && (
          <CheckoutReview
            key={checkout.quote.confirmation_id}
            checkout={checkout}
            busy={busy || cartLoading}
            onApprove={approveCheckout}
            onRefresh={previewOrder}
            onDismiss={() => setCheckout(undefined)}
          />
        )}
      </div>
    )
  }

  return (
    <>
      {switchChoice?.cart.restaurant && <CartSwitchDialog
        from={switchChoice.cart.restaurant.name}
        count={switchChoice.cart.lines.reduce((total, line) => total + line.quantity, 0)}
        destination={`${switchChoice.dish.name} from ${switchChoice.restaurant.name}`}
        confirm={switchCart} cancel={() => setSwitchChoice(undefined)}
      />}
      <div className={`workspace view-${activeView} ${showDesktopRightRail ? 'has-right-rail' : ''}`}>
        <nav className="left-rail" aria-label="Workspace navigation">
          <SidebarNav
            activeView={activeView}
            activeOrdersCount={activeOrdersCount}
            history={history}
            ai={aiMode}
            profileSummary={profileSummary}
            onNavigate={navigateTo}
          />
        </nav>

        <div className="center-column" ref={centerRef}>
          <Genie
            token={token}
            cart={cart}
            cartChanging={saving}
            orders={orders}
            tracking={tracking}
            memory={memory}
            onEnableMemory={() => setMemory({ since: null })}
            contextVersion={`${profile.version}:${placeVersion}`}
            onChoosePlace={() => setPlaceOpen(true)}
            hidden={activeView !== 'chat'}
            notice={<AllergyNotice profile={profile} onFix={() => navigateTo('account')}>Genie won’t suggest or add dishes until you clarify it.</AllergyNotice>}
            headerControls={
              <div className="genie-summary-controls">
                {renderPlaceButton()}
                {renderTraceButton()}
                {renderCartButton('Toggle cart')}
              </div>
            }
            onInspectTrace={openTraceInspector}
            onCart={value => applyCartUpdate(value, true)}
            onTraceUpdate={handleTrace}
            onHistoryChange={handleHistory}
            onOrderEvent={handleOrderEvent}
            onChatOrderChange={setChatOrderId}
            onRefreshTracking={() => setOrdersRefresh(n => n + 1)}
          />

          {activeView === 'catalog' && (
            <section id="catalog-section" className="view-surface view-wide shop" aria-label="Catalog">
              <div className="view-header">
                <div>
                  <h1 className="view-title">{menu?.name ?? 'Catalog'}</h1>
                  <p className="muted-copy">{dietName(profile.diet)}{profile.budget ? ` · up to ₹${profile.budget}` : ''} in {profile.city}</p>
                </div>
                <div className="view-header-actions">
                  {renderPlaceButton()}
                  {menu && (
                    <button type="button" className="btn-soft btn-compact" onClick={() => browse()}>
                      <ArrowLeft aria-hidden size={14} />
                      <span>All restaurants</span>
                    </button>
                  )}
                  {!menu && (
                    <button type="button" className="btn-soft btn-compact catalog-group" onClick={() => navigateTo('group')}>
                      <Users aria-hidden size={14} />
                      <span>Order as a group</span>
                    </button>
                  )}
                  {renderCartButton('Toggle cart')}
                </div>
              </div>

              <AllergyNotice profile={profile} onFix={() => navigateTo('account')}>You can look through menus, but nothing can be added. Dishes may contain it.</AllergyNotice>
              {catalogError && <div className="inline-alert" role="alert">
                <span>{catalogError}</span>
                <button type="button" className="btn-soft btn-compact" disabled={browsing} onClick={() => browse(menu?.id, 0, query)}>Try again</button>
              </div>}
              <fieldset disabled={browsing || catalogLoading} className="catalog-fieldset">
                <form className="search-form" onSubmit={e => { e.preventDefault(); browse(menu?.id, 0, query) }}>
                  <div className="search-input-wrap">
                    <Search aria-hidden size={16} />
                    <input
                      aria-label="Search menu or restaurants"
                      type="search"
                      maxLength={80}
                      value={query}
                      onChange={e => setQuery(e.target.value)}
                      placeholder="Search restaurants or dishes by name…"
                    />
                  </div>
                  <button type="submit" className="btn-primary">Search</button>
                </form>

                {!menu && <div className="catalog-tools">
                  <label>Show <select value={availability} onChange={e => {
                    const status = e.target.value as typeof availability
                    availabilityRef.current = status; setAvailability(status); browse(undefined, 0, query)
                  }}>
                    <option value="open">Open now</option><option value="all">All places</option><option value="closed">Closed now</option>
                  </select></label>
                  <button type="button" className="btn-soft" disabled={viewOnly} title={viewOnly ? 'Clarify your allergy first' : undefined} onClick={suggestNow}>Suggestions for this time</button>
                </div>}
                {timeLabel && <p className="muted-copy">{timeLabel}. Based on listed opening hours, not live kitchen status.</p>}

                <p className="view-footnote">
                  We check listed allergens only, and kitchens may mix ingredients. Photos are generated examples.
                </p>

                {catalogLoading && !page && <CatalogSkeleton count={4} />}
                {page && !page.matches.length && (
                  <div className="empty-state empty-hero">
                    <span className="empty-icon" aria-hidden="true">
                      <Search size={22} />
                    </span>
                    <h3>{searched ? `Nothing found for “${searched}”` : 'Nothing to show right now'}</h3>
                    <p className="muted-copy">We looked in {profile.city} for {dietName(profile.diet).toLowerCase()} dishes that fit your profile{availability === 'open' ? ', at places open now' : ''}. Try another word, or change your diet, allergies or budget in Account.</p>
                    <button type="button" className="btn-soft" onClick={() => browse()}>
                      Show everything
                    </button>
                  </div>
                )}

                <div className="catalog-grid">
                  {page?.matches.map(({ restaurant, dish, eta: estimate, orderable }, position) => (
                    <FoodCard
                      key={dish.id}
                      restaurant={restaurant}
                      dish={dish}
                      eta={estimate}
                      isMenuView={Boolean(menu)}
                      eager={position < 6}
                      actions={
                        menu ? (
                          <button
                            type="button"
                            className="btn-primary"
                            disabled={!orderable || !cart || cartLoading || busy}
                            onClick={() => addDish(dish, restaurant)}
                          >
                            {orderable ? 'Add ' + dish.name : viewOnly ? 'View only' : 'Unavailable'}
                          </button>
                        ) : (<>
                          {closingNotes[dish.id] && <span className="badge badge-danger">{closingNotes[dish.id]}</span>}
                          <button
                            type="button"
                            className="btn-soft"
                            onClick={() => browse(restaurant.id)}
                          >
                            View menu
                          </button>
                        </>)
                      }
                    />
                  ))}
                </div>

                {page && page.next_offset !== null && (
                  <div className="pagination-row">
                    <button
                      type="button"
                      className="btn-soft"
                      onClick={() => browse(menu?.id, page.next_offset!, query)}
                    >
                      Next page
                    </button>
                  </div>
                )}
              </fieldset>
            </section>
          )}

          <OrderTracker
            token={token}
            cart={cartLoading ? undefined : settledCart}
            activeOrderId={activeView === 'chat' ? chatOrderId ?? activeOrderId : activeOrderId}
            refreshKey={ordersRefresh}
            hidden={activeView !== 'orders'}
            followInChat={activeView === 'chat' && Boolean(chatOrderId)}
            onOrdersLoaded={setOrders}
            onTrackingChange={setTracking}
            onSelectOrder={setActiveOrderId}
            onCancelled={() => setOrdersRefresh(n => n + 1)}
            onCartReplaced={next => {
              applyCartUpdate(next, true)
              if (!desktop) setCartDrawerOpen(true)
            }}
            onOpenCart={revealCart}
            onRefreshCart={refresh}
            onGoToChat={() => navigateTo('chat')}
            onBrowse={() => navigateTo('catalog')}
            onViewOrder={showOrder}
            headerControls={renderCartButton('Toggle cart')}
          />

          <PreferenceMemory
              hidden={activeView !== 'memory'}
              token={token}
              profile={profile}
              orders={orders}
              cart={cart}
              memory={memory}
              onMemoryChange={setMemory}
              onAddDish={addDish}
              headerControls={renderCartButton('Toggle cart')}
            />

          <GroupOrder
            hidden={activeView !== 'group'}
            token={token}
            profile={profile}
            cart={cartLoading ? undefined : settledCart}
            onFixAllergy={() => navigateTo('account')}
            onTrackOrder={showOrder}
            onOrderChange={() => setOrdersRefresh(n => n + 1)}
            onCommerceChange={() => {
              void account<Cart>('/cart', 'GET', token).then(applyCartUpdate, failure => { setError(warning(failure)); setCartLoadFailed(true) })
              setOrdersRefresh(n => n + 1)
            }}
            destination={renderPlaceButton()}
            hasDestination={Boolean(place)}
          />

          {activeView === 'account' && (
            <section id="account-section" className="view-surface view-narrow" aria-label="Account and preferences">
              <div className="view-header-actions account-cart-row">{renderCartButton('Toggle cart')}</div>
              {accountPanel}
              <section className="saved-addresses" aria-label="Delivery address">
                <div>
                  <h3>Delivery address</h3>
                  <p className="muted-copy">Used only to estimate delivery times in {profile.city}.</p>
                </div>
                {renderPlaceButton()}
              </section>
            </section>
          )}
        </div>

        {showDesktopRightRail && (
          <aside className="right-rail" aria-label={showDesktopCart && showDesktopTrace ? 'Cart and MCP trace' : showDesktopCart ? 'Cart' : 'MCP trace'}>
            <div className="rail-stack">
              {showDesktopCart && renderCartContent(false)}
              {showDesktopTrace && (
                <TracePanel
                  entries={traceEntries}
                  turns={history}
                  live={traceLive}
                  onClose={() => setTraceOpen(false)}
                />
              )}
            </div>
          </aside>
        )}
      </div>

      <nav className="mobile-bottom-nav" aria-label="Primary navigation">
        {([
          { id: 'chat', label: 'Genie', icon: <MessagesSquare aria-hidden size={18} /> },
          { id: 'catalog', label: 'Catalog', icon: <Store aria-hidden size={18} /> },
          { id: 'group', label: 'Group', icon: <Users aria-hidden size={18} /> },
          { id: 'orders', label: 'Orders', icon: <Truck aria-hidden size={18} />, dot: activeOrdersCount > 0 },
          { id: 'memory', label: 'Memory', icon: <Sparkles aria-hidden size={18} /> },
          { id: 'account', label: 'Account', icon: <User aria-hidden size={18} /> },
        ] as { id: ViewId; label: string; icon: ReactNode; dot?: boolean }[]).map(tab => {
          const active = activeView === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              className={`bottom-tab ${active ? 'is-active' : ''}`}
              aria-current={active ? 'page' : undefined}
              onClick={() => navigateTo(tab.id)}
            >
              <span className="bottom-tab-icon">
                {tab.icon}
                {tab.dot && <span className="bottom-tab-dot" aria-hidden="true" />}
              </span>
              <span>{tab.label}</span>
            </button>
          )
        })}
      </nav>

      {placeOpen && <DeliverySheet token={token} city={profile.city} places={addresses} onChanged={placeChanged} onClose={() => setPlaceOpen(false)} />}

      <Drawer open={cartDrawerOpen} title="Cart" side="right" onClose={() => setCartDrawerOpen(false)}>
        {renderCartContent(true)}
      </Drawer>

      <Drawer open={traceDrawerOpen} title="MCP trace" side="right" onClose={() => setTraceDrawerOpen(false)}>
        <TracePanel entries={traceEntries} turns={history} live={traceLive} hideTitle />
      </Drawer>
    </>
  )
}
