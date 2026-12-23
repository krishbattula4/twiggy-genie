import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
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
  Wallet,
  Workflow,
  X,
} from 'lucide-react'
import {
  account,
  AccountError,
  formatEta,
  formatRupees,
  type Address,
  type Cart,
  type OrderReceipt,
  type Page,
  type Preview,
  type TraceEntry,
} from './api'
import type { Session } from './Account'
import { Drawer } from './components/Drawer'
import { FoodCard } from './components/FoodCard'
import { OrderTracker } from './components/OrderTracker'
import { PreferenceMemory } from './components/PreferenceMemory'
import { CartSkeleton, CatalogSkeleton } from './components/Skeletons'
import { TracePanel } from './components/TracePanel'
import { GroupOrder } from './GroupOrder'
import { Genie, type HistoryRecord } from './Genie'

export type { Cart, Page, Preview }
export type ViewId = 'chat' | 'catalog' | 'orders' | 'memory' | 'account'

const TERMINAL_ORDER = new Set(['DELIVERED', 'CANCELLED'])

function isDesktopViewport() {
  return typeof window !== 'undefined' && window.matchMedia('(min-width: 68rem)').matches
}

function warning(error: unknown) {
  if (error instanceof AccountError) {
    return error.status === 401 ? 'Sign in again to continue.' : error.message
  }
  return 'Connection interrupted. Refresh your cart before retrying.'
}

function BudgetMeter({ totalPaise, budgetRupees }: { totalPaise: number; budgetRupees: number | null }) {
  if (budgetRupees == null) {
    return (
      <div className="budget-box">
        <span className="budget-label">
          <Wallet aria-hidden size={14} />
          <span>No default budget saved</span>
        </span>
      </div>
    )
  }
  const capPaise = budgetRupees * 100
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
          {formatRupees(totalPaise)} / ₹{budgetRupees.toLocaleString('en-IN')}
        </span>
      </div>
      <div
        className="budget-track"
        role="progressbar"
        aria-label="Cart budget usage"
        aria-valuemin={0}
        aria-valuemax={budgetRupees}
        aria-valuenow={Math.min(budgetRupees, Math.round(totalPaise / 100))}
      >
        <span style={{ width: `${pct}%` }} />
      </div>
      <p className="budget-caption tabular">
        {state === 'over'
          ? `Over budget by ${formatRupees(Math.abs(remainingPaise))}`
          : state === 'near'
            ? `${formatRupees(remainingPaise)} remaining (near limit)`
            : `${formatRupees(remainingPaise)} remaining`}
      </p>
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
              <span>Recent turns</span>
            </h2>
            <span className="sidebar-mode-note">{ai ? 'AI-assisted' : 'Local'}</span>
          </div>
          <ul className="history-list">
            {[...history].reverse().slice(0, 6).map(item => (
              <li key={item.request_id}>
                <button
                  type="button"
                  className="history-item"
                  onClick={() => onNavigate('chat')}
                >
                  <div className="history-item-top">
                    <strong className="history-intent">{item.intent}</strong>
                    {item.tools.length > 0 && (
                      <span className="muted-code">{item.tools.length}</span>
                    )}
                  </div>
                  <p className="history-snippet">
                    {(item.replies.slice(1).join(' ') || item.error || 'Completed').slice(0, 56)}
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
  onAddressChange,
  addressRefresh = 0,
}: {
  session: Session
  accountPanel: ReactNode
  onAddressChange?: () => void
  addressRefresh?: number
}) {
  const { token, profile } = session
  const [activeView, setActiveView] = useState<ViewId>('chat')
  const [page, setPage] = useState<Page>()
  const [cart, setCart] = useState<Cart>()
  const [addresses, setAddresses] = useState<Address[]>([])
  const [quote, setQuote] = useState<Preview>()
  const [addingDestination, setAddingDestination] = useState(false)
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [initialLoading, setInitialLoading] = useState(true)
  const [reload, setReload] = useState(0)
  const [traceEntries, setTraceEntries] = useState<TraceEntry[]>([])
  const [traceLive, setTraceLive] = useState(false)
  const [history, setHistory] = useState<HistoryRecord[]>([])
  const [aiMode, setAiMode] = useState(false)
  const [orders, setOrders] = useState<OrderReceipt[]>([])
  const [ordersRefresh, setOrdersRefresh] = useState(0)
  const [activeOrderId, setActiveOrderId] = useState<string | undefined>()

  // Independently collapsible right panels on desktop & separate drawers on mobile
  const [cartOpen, setCartOpen] = useState(false)
  const [traceOpen, setTraceOpen] = useState(false)
  const [cartDrawerOpen, setCartDrawerOpen] = useState(false)
  const [traceDrawerOpen, setTraceDrawerOpen] = useState(false)
  const prevCartCountRef = useRef<number | null>(null)

  const refresh = () => {
    setQuery('')
    setReload(n => n + 1)
  }

  useEffect(() => {
    let active = true
    setBusy(true)
    setQuote(undefined)
    setError('')
    const load = async () => {
      try {
        const [current, restaurants, savedAddresses] = await Promise.all([
          account<Cart>('/cart', 'GET', token),
          account<Page>('/restaurants', 'GET', token),
          account<Address[]>('/addresses', 'GET', token).catch(() => [] as Address[]),
        ])
        if (active) {
          setCart(current)
          prevCartCountRef.current = current.lines.reduce((sum, line) => sum + line.quantity, 0)
          setPage(restaurants)
          setAddresses(savedAddresses)
        }
      } catch (e) {
        if (active) setError(warning(e))
      } finally {
        if (active) {
          setBusy(false)
          setInitialLoading(false)
        }
      }
    }
    void load()
    return () => { active = false }
  }, [token, reload, profile.version, addressRefresh])

  const run = useCallback(async (work: () => Promise<void>) => {
    setBusy(true)
    setError('')
    setQuote(undefined)
    try {
      await work()
    } catch (e) {
      setError(warning(e))
    } finally {
      setBusy(false)
    }
  }, [])

  function browse(menu?: string, offset = 0, text = '') {
    void run(async () => {
      const args = new URLSearchParams({ query: text, offset: String(offset) })
      const path = menu ? '/' + menu + '/menu' : ''
      const data = await account<Page>(`/restaurants${path}?${args}`, 'GET', token)
      setPage(data)
      setQuery(text)
    })
  }

  function applyCartUpdate(nextCart: Cart, autoReveal = false) {
    const nextCount = nextCart.lines.reduce((sum, line) => sum + line.quantity, 0)
    const prevCount = prevCartCountRef.current ?? 0
    prevCartCountRef.current = nextCount
    setCart(current => current?.cart_id === nextCart.cart_id && current.version > nextCart.version ? current : nextCart)
    setQuote(undefined)
    if (autoReveal && nextCount > prevCount && isDesktopViewport()) {
      setCartOpen(true)
    }
  }

  function edit(method: 'POST' | 'PUT' | 'DELETE', id?: string, quantity = 1) {
    if (!cart) return
    void run(async () => {
      const guard = { expected_version: cart.version, idempotency_key: crypto.randomUUID() }
      const path = method === 'POST' ? '/items' : id ? '/items/' + id : ''
      const options = method === 'DELETE'
        ? `?expected_version=${guard.expected_version}&idempotency_key=${guard.idempotency_key}` : ''
      const updated = await account<Cart>(`/cart${path}${options}`, method, token, method === 'DELETE'
        ? undefined : { ...guard, quantity, ...(method === 'POST' && { dish_id: id }) })
      applyCartUpdate(updated, method === 'POST')
    })
  }

  function destination(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const latText = String(data.get('lat') ?? '').trim()
    const lngText = String(data.get('lng') ?? '').trim()
    const lat = Number(latText)
    const lng = Number(lngText)
    if (!latText || !lngText || !Number.isFinite(lat) || !Number.isFinite(lng)
        || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      setError('Enter valid latitude and longitude for your destination.')
      return
    }
    void run(async () => {
      await account('/addresses', 'POST', token, {
        city: profile.city,
        address_text: data.get('address'),
        lat,
        lng,
      })
      setAddingDestination(false)
      onAddressChange?.()
      refresh()
    })
  }

  function selectDefaultDestination(addressId: string) {
    void run(async () => {
      await account<Address>(`/addresses/${encodeURIComponent(addressId)}/default`, 'PUT', token)
      setAddingDestination(false)
      onAddressChange?.()
      refresh()
    })
  }

  function navigateTo(view: ViewId) {
    setCartDrawerOpen(false)
    setTraceDrawerOpen(false)
    setActiveView(view)
    if (typeof window !== 'undefined') {
      window.scrollTo({ top: 0, behavior: 'smooth' })
    }
  }

  function toggleCartPanel() {
    if (isDesktopViewport()) {
      setCartOpen(open => !open)
    } else {
      setCartDrawerOpen(true)
    }
  }

  function toggleTracePanel() {
    if (isDesktopViewport()) {
      setTraceOpen(open => !open)
    } else {
      setTraceDrawerOpen(true)
    }
  }

  function openTraceInspector() {
    if (isDesktopViewport()) {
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
  const itemCount = cart?.lines.reduce((sum, line) => sum + line.quantity, 0) ?? 0
  const activeOrdersCount = orders.filter(order => !TERMINAL_ORDER.has(order.status)).length
  const profileSummary = `${profile.city} · ${profile.diet}${profile.budget ? ' · ₹' + profile.budget : ''}`
  const cityAddresses = addresses.filter(addr => addr.city === profile.city)
  const defaultAddress = cityAddresses.find(addr => addr.is_default)

  const traceOk = traceEntries.filter(item => !item.running && item.outcome === 'ok').length
  const traceErr = traceEntries.filter(item => !item.running && item.outcome !== 'ok').length
  const traceTotalMs = traceEntries.reduce((sum, item) => sum + (item.running ? 0 : item.ms || 0), 0)
  const traceSummaryLabel = traceLive
    ? 'Running…'
    : traceEntries.length > 0
      ? traceErr > 0
        ? `${traceOk}/${traceEntries.length} ok · ${traceErr} err · ${traceTotalMs} ms`
        : `${traceOk}/${traceEntries.length} ok · ${traceTotalMs} ms`
      : 'Trace'

  const showDesktopCart = (activeView === 'chat' || activeView === 'catalog') && cartOpen
  const showDesktopTrace = activeView === 'chat' && traceOpen
  const showDesktopRightRail = showDesktopCart || showDesktopTrace

  function renderCartButton(ariaLabel = 'Toggle cart') {
    const isExpanded = isDesktopViewport() ? cartOpen : cartDrawerOpen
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
            ? `Cart · ${itemCount} · ${formatRupees(cart?.total_paise ?? 0)}`
            : 'Cart'}
        </span>
      </button>
    )
  }

  function renderTraceButton() {
    const isExpanded = isDesktopViewport() ? traceOpen : traceDrawerOpen
    return (
      <button
        type="button"
        className={`summary-pill trace-pill ${traceLive ? 'is-live' : traceErr > 0 ? 'has-error' : traceEntries.length > 0 ? 'has-trace' : ''} ${isExpanded ? 'is-open' : ''}`}
        aria-expanded={isExpanded}
        aria-label="Toggle MCP trace inspector"
        onClick={toggleTracePanel}
      >
        {traceLive ? <Activity aria-hidden size={14} /> : <Workflow aria-hidden size={14} />}
        <span className="tabular">{traceSummaryLabel}</span>
      </button>
    )
  }

  function renderCartContent(inDrawer = false) {
    return (
      <div className="cart-panel">
        <div className="section-head">
          {inDrawer ? (
            <span className="muted-copy tabular">
              {itemCount > 0 ? `${itemCount} item${itemCount === 1 ? '' : 's'} in cart` : 'Basket summary'}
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
              disabled={busy}
              aria-label="Refresh cart"
              title="Refresh cart"
            >
              <RefreshCw aria-hidden size={14} className={busy ? 'spin' : ''} />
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

        <BudgetMeter totalPaise={cart?.total_paise ?? 0} budgetRupees={profile.budget} />

        {error && (
          <p className="inline-alert" aria-live="assertive">
            <AlertCircle aria-hidden size={15} />
            <span>{error}</span>
          </p>
        )}

        {initialLoading && !cart && <CartSkeleton />}

        <fieldset disabled={busy} className="cart-fieldset">
          {cart?.lines.length === 0 && (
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
                  Browse catalog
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

          {cart?.lines.map(({ dish, quantity, subtotal_paise, blockers }) => (
            <article key={dish.id} className="cart-line">
              <div className="cart-line-top">
                <div>
                  <h3 className="cart-line-title">{dish.name} · {dish.id}</h3>
                  <p className="muted-copy tabular">
                    {quantity} × ₹{dish.price} = {formatRupees(subtotal_paise)}
                  </p>
                </div>
              </div>
              {blockers.length > 0 && (
                <p className="inline-warn">{blockers.join(', ').replaceAll('_', ' ')}</p>
              )}
              <div className="cart-line-controls">
                <div className="qty-stepper">
                  <button
                    type="button"
                    className="stepper-btn"
                    aria-label={'Decrease ' + dish.id}
                    disabled={quantity <= 1}
                    onClick={() => edit('PUT', dish.id, quantity - 1)}
                  >
                    −
                  </button>
                  <span className="tabular qty-value">{quantity}</span>
                  <button
                    type="button"
                    className="stepper-btn"
                    aria-label={'Increase ' + dish.id}
                    disabled={quantity >= 99}
                    onClick={() => edit('PUT', dish.id, quantity + 1)}
                  >
                    +
                  </button>
                </div>
                <button
                  type="button"
                  className="btn-ghost remove-btn"
                  onClick={() => edit('DELETE', dish.id)}
                >
                  Remove
                </button>
              </div>
            </article>
          ))}

          {cart && cart.lines.length > 0 && (
            <div className="cart-footer">
              <div className="cart-total-row">
                <strong>Total {formatRupees(cart.total_paise)}</strong>
                <span className="muted-copy tabular">{formatEta(cart.eta)}</span>
              </div>

              {defaultAddress && (
                <div className="cart-dest-pill">
                  <MapPin aria-hidden size={13} />
                  <div>
                    <strong>{defaultAddress.address_text ?? 'Simulated destination'}</strong>
                    <span>{defaultAddress.city} · Unverified pin</span>
                  </div>
                  {cityAddresses.length > 1 && (
                    <select
                      aria-label="Choose saved destination"
                      className="dest-select"
                      value={defaultAddress.id}
                      onChange={e => selectDefaultDestination(e.target.value)}
                    >
                      {cityAddresses.map(addr => (
                        <option key={addr.id} value={addr.id}>
                          {addr.address_text ?? addr.city}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              )}

              {defaultAddress && !addingDestination && (
                <button type="button" className="btn-soft btn-compact" onClick={() => setAddingDestination(true)}>
                  Add destination
                </button>
              )}
              {cart.blockers.length > 0 && (
                <p className="inline-warn">
                  Check before preview — {cart.blockers.join(', ').replaceAll('_', ' ')}
                </p>
              )}
              {cart.eta?.destination_type === 'outside_catalog_coverage' && (
                <p className="inline-warn">Choose or add a destination within {profile.city}'s catalog coverage to preview your order.</p>
              )}

              {(!inDrawer || !isDesktopViewport()) &&
                (cart.blockers.includes('destination_missing') || addingDestination) && (
                <form className="destination-form" onSubmit={destination}>
                  <p className="muted-copy">
                    Enter your actual latitude and longitude in {profile.city}. Estimates are simulated and available only within catalog coverage.
                  </p>
                  <label>
                    Destination label
                    <input name="address" placeholder="e.g. Home, Desk, Studio" required maxLength={300} />
                  </label>
                  <div className="coord-grid">
                    <label>
                      Latitude
                      <input name="lat" type="number" min={-90} max={90} step="any" required />
                    </label>
                    <label>
                      Longitude
                      <input name="lng" type="number" min={-180} max={180} step="any" required />
                    </label>
                  </div>
                  <button type="submit" className="btn-soft">Save destination</button>
                </form>
              )}

              <div className="cart-actions">
                <button
                  type="button"
                  className="btn-primary"
                  disabled={cart.blockers.length > 0 || cart.eta?.total_minutes == null}
                  onClick={() => run(async () => {
                    const result = await account<Preview>('/orders/preview', 'POST', token,
                      { expected_version: cart.version, idempotency_key: crypto.randomUUID() })
                    applyCartUpdate(result.cart, false)
                    setQuote(result)
                  })}
                >
                  Preview order
                </button>
                <button type="button" className="btn-ghost" onClick={() => edit('DELETE')}>
                  <Trash2 aria-hidden size={14} />
                  <span>Clear cart</span>
                </button>
              </div>
            </div>
          )}
        </fieldset>

        {quote && (
          <article className="quote-card">
            <h3>Simulated preview · {formatRupees(quote.cart.total_paise)}</h3>
            <p className="muted-copy">{quote.destination.address_text ?? 'Simulated destination'} · {quote.destination.city}</p>
            <p className="muted-copy tabular">
              {quote.approvals_required} approval(s) required. Expires at {new Date(quote.expires_at).toLocaleTimeString()}.
            </p>
            <p className="muted-copy">No order has been placed. Review with Genie to confirm the simulation.</p>
          </article>
        )}
      </div>
    )
  }

  return (
    <>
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

        <div className="center-column">
          <Genie
            key={token}
            token={token}
            cart={cart}
            contextVersion={`${profile.version}:${addressRefresh}`}
            hidden={activeView !== 'chat'}
            headerControls={
              <div className="genie-summary-controls">
                {renderTraceButton()}
                {renderCartButton('Toggle cart')}
              </div>
            }
            onInspectTrace={openTraceInspector}
            onCart={value => applyCartUpdate(value, true)}
            onTraceUpdate={handleTrace}
            onHistoryChange={handleHistory}
            onOrderEvent={handleOrderEvent}
          />

          {activeView === 'catalog' && (
            <section id="catalog-section" className="view-surface view-wide shop" aria-label="Catalog">
              <div className="view-header">
                <div>
                  <h1 className="view-title">{menu?.name ?? 'Catalog'}</h1>
                  <p className="muted-copy">
                    {profile.city} · {profile.diet} · {profile.budget ? 'Budget ₹' + profile.budget : 'No saved budget'}
                  </p>
                </div>
                <div className="view-header-actions">
                  {menu && (
                    <button type="button" className="btn-soft btn-compact" onClick={() => browse()}>
                      <ArrowLeft aria-hidden size={14} />
                      <span>All restaurants</span>
                    </button>
                  )}
                  {renderCartButton('Toggle cart')}
                </div>
              </div>

              <fieldset disabled={busy} className="catalog-fieldset">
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

                <p className="view-footnote">
                  Only listed allergens are checked. Cross-contact is unknown. Representative images are generated and may differ from the actual dish or serving.
                </p>

                {busy && !page && <CatalogSkeleton count={4} />}
                {page && !page.matches.length && (
                  <div className="empty-state empty-hero">
                    <span className="empty-icon" aria-hidden="true">
                      <Search size={22} />
                    </span>
                    <h3>No matches for these filters</h3>
                    <p className="muted-copy">Try clearing your search or updating diet/budget settings in Account.</p>
                    <button type="button" className="btn-soft" onClick={() => browse()}>
                      Reset filters
                    </button>
                  </div>
                )}

                <div className="catalog-grid">
                  {page?.matches.map(({ restaurant, dish, eta: estimate, orderable }) => (
                    <FoodCard
                      key={dish.id}
                      restaurant={restaurant}
                      dish={dish}
                      eta={estimate}
                      isMenuView={Boolean(menu)}
                      actions={
                        menu ? (
                          <button
                            type="button"
                            className="btn-primary"
                            disabled={!orderable || !cart}
                            onClick={() => edit('POST', dish.id)}
                          >
                            {orderable ? 'Add ' + dish.id : 'Unavailable'}
                          </button>
                        ) : (
                          <button
                            type="button"
                            className="btn-soft"
                            onClick={() => browse(restaurant.id)}
                          >
                            View menu
                          </button>
                        )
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
            activeOrderId={activeOrderId}
            refreshKey={ordersRefresh}
            hidden={activeView !== 'orders'}
            onOrdersLoaded={setOrders}
            onSelectOrder={setActiveOrderId}
            onCancelled={() => setOrdersRefresh(n => n + 1)}
            onGoToChat={() => navigateTo('chat')}
          />

          <PreferenceMemory
              hidden={activeView !== 'memory'}
              token={token}
              profile={profile}
              orders={orders}
              cartVersion={cart?.version}
              onAddDish={dishId => edit('POST', dishId, 1)}
            />

          {activeView === 'account' && (
            <section id="account-section" className="view-surface view-narrow" aria-label="Account and preferences">
              {accountPanel}
              <GroupOrder key={token} token={token} onCommerceChange={refresh} />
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

      <Drawer open={cartDrawerOpen} title="Cart" side="right" onClose={() => setCartDrawerOpen(false)}>
        {renderCartContent(true)}
      </Drawer>

      <Drawer open={traceDrawerOpen} title="MCP trace" side="right" onClose={() => setTraceDrawerOpen(false)}>
        <TracePanel entries={traceEntries} turns={history} live={traceLive} hideTitle />
      </Drawer>
    </>
  )
}
