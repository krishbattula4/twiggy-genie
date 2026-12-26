import { useCallback, useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { ArrowLeft, Check, Copy, Link2, Lock, Plus, Search, Share2, ShoppingBag, Star, Users } from 'lucide-react'
import { account, AccountError, type CustomerSession, dependable, type Dish, formatEta, formatRupees, type Cart, type Preview, type Profile, type Restaurant, syncServerClock } from './api'
import { AllergyNotice } from './components/Allergens'
import { CartSwitchDialog } from './components/CartSwitchDialog'
import { ConfirmDialog } from './components/ConfirmDialog'
import { placeName } from './components/DeliveryPlace'
import { DietBadge } from './components/FoodCard'
import { FoodPhoto } from './components/FoodPhoto'
import { OrderCelebration, OrderProgress, type Celebration, type TrackedOrder } from './components/OrderProgress'

const REFRESH_MS = 3000
const SLOWEST_REFRESH_MS = 30000
const SAVE_ATTEMPTS = 12
const PAGE = 12

type GroupRef = { id: string; owner: boolean; state: string; expires_at: string }
type Member = { alias: string; self: boolean; items: Record<string, number>; subtotal_paise: number }
type Group = GroupRef & {
  blocked?: boolean
  needs_clarification?: boolean
  version: number; total_paise: number; budget_paise: number; invitation_expires_at?: string | null
  restaurant_id?: string | null; restaurant_name?: string | null
  item_details?: Record<string, { name: string; unit_paise: number }>
  members: Member[]
  review?: { action: string; stage: number; quote: Preview } | null
  receipt?: { order_id: string } | null
  progress?: TrackedOrder | null
  invite?: string
}
type MenuDish = Dish & { affordable: boolean }
type Menu = {
  restaurant: Restaurant | null
  fixed: boolean
  meal_period: string | null
  cuisines: string[]
  more: boolean
  restaurants: { restaurant: Restaurant; matching: number; dishes: MenuDish[] }[]
}

const STATE_LABEL: Record<string, string> = { OPEN: 'Choosing dishes', LOCKED: 'Host is checking out', PLACED: 'Order placed' }
const time = (value: string) => new Date(value).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
const memberName = (member: Member) => `${member.alias === 'Owner' ? 'Host' : member.alias}${member.self ? ' (you)' : ''}`
const plural = (count: number, word: string) => `${count} ${word}${count === 1 ? '' : 's'}`

const GROUP_MESSAGES: Record<string, string> = {
  over_budget: 'That goes over the group budget or a member’s saved budget. Choose something cheaper or fewer items.',
  diet_conflict: 'That dish does not suit everyone’s diet.',
  allergen_conflict: 'That dish lists an allergen someone in the group avoids.',
  allergen_unknown: 'Someone’s allergy can’t be confirmed with our menus, so the group can’t add dishes. Ask everyone to check Allergies in Account.',
  different_restaurant: 'The group is already ordering from another restaurant.',
  group_locked: 'The host is checking out, so dishes cannot change now.',
  group_limit: 'This group is full, or you already host ten active groups.',
  destination_missing: 'Choose a delivery address first.',
}

function explain(error: unknown) {
  if (error instanceof AccountError) {
    if (error.status === 404) return 'This group has ended or does not exist.'
    if (error.status === 429) return 'Too many updates at once. Wait a moment and try again.'
    return GROUP_MESSAGES[error.code ?? ''] ?? error.message
  }
  return error instanceof Error && error.message && !/fetch|abort|timed? ?out/i.test(error.message)
    ? error.message : 'We could not reach the server. Check your connection, then try again. Nothing is lost or added twice.'
}

/** The token stays in the fragment, so browsers never send it to a server in a URL. */
function parseInvite(value: string) {
  const at = value.indexOf('#group=')
  const [id, token] = at < 0 ? [] : value.slice(at + 7).trim().split(':')
  return id && token && /^[a-f0-9-]{36}$/.test(id) && /^[\w-]{20,64}$/.test(token) ? { id, token } : null
}

function Stepper({ name, quantity, canAdd, onChange }: { name: string; quantity: number; canAdd: boolean; onChange: (quantity: number) => void }) {
  return (
    <div className="qty-stepper" role="group" aria-label={`Quantity of ${name}`}>
      <button type="button" className="stepper-btn" aria-label={quantity === 1 ? `Remove ${name}` : `Decrease ${name}`} onClick={() => onChange(quantity - 1)}>−</button>
      <span className="qty-value tabular" aria-live="polite">{quantity}</span>
      <button type="button" className="stepper-btn" aria-label={`Increase ${name}`} disabled={!canAdd || quantity >= 99} onClick={() => onChange(quantity + 1)}>+</button>
    </div>
  )
}

export function GroupOrder({ hidden, token, profile, cart, destination, hasDestination, onCommerceChange, onOrderChange, onTrackOrder, onFixAllergy }: {
  hidden: boolean
  token: CustomerSession
  profile: Profile
  cart?: Cart
  destination: ReactNode
  hasDestination: boolean
  onCommerceChange: () => void
  onOrderChange: () => void
  onTrackOrder: (orderId: string) => void
  onFixAllergy: () => void
}) {
  const [group, setGroup] = useState<Group>()
  const [groups, setGroups] = useState<GroupRef[]>()
  const [budget, setBudget] = useState(String(profile.budget ?? 1000))
  const [invite, setInvite] = useState(() => parseInvite(window.location.hash))
  const [link, setLink] = useState('')
  const [share, setShare] = useState('')
  const [copied, setCopied] = useState(false)
  const [text, setText] = useState('')
  const [query, setQuery] = useState('')
  const [suggested, setSuggested] = useState(false)
  const [restaurantId, setRestaurantId] = useState<string>()
  const [limit, setLimit] = useState(PAGE)
  const [menu, setMenu] = useState<Menu>()
  const [cuisines, setCuisines] = useState<string[]>([])
  const [menuError, setMenuError] = useState('')
  const [wanted, setWanted] = useState<Record<string, number>>({})
  const [replaceCart, setReplaceCart] = useState<Cart>()
  const [secondOpen, setSecondOpen] = useState(false)
  const [celebration, setCelebration] = useState<Celebration | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [waiting, setWaiting] = useState('')
  const [unreached, setUnreached] = useState(false)
  const [now, setNow] = useState(Date.now())
  const inFlight = useRef(false)
  const creation = useRef<{ budget: number; key: string } | undefined>(undefined)
  const current = useRef<Group | undefined>(undefined)
  const queue = useRef(new Map<string, number>())
  const saving = useRef(false)
  const opened = useRef(false)
  const basket = useRef<HTMLElement>(null)
  const heading = useRef<HTMLDivElement>(null)
  const orderChanged = useRef(onOrderChange)
  useEffect(() => { orderChanged.current = onOrderChange }, [onOrderChange])

  /** Newer versions win, so a slow refresh can never undo a member's change on screen. */
  const show = useCallback((next: Group) => {
    const before = current.current
    if (before?.id === next.id && before.version > next.version) return
    const summary = { ...next }
    delete summary.invite
    if (summary.progress) syncServerClock(summary.progress)
    if (before?.id === next.id && next.progress && before.progress?.status !== next.progress.status) {
      // Orders reads the host's change and celebrates it. Guests have no order of their own there.
      if (next.owner && before.progress) orderChanged.current()
      const kind = next.owner ? null : !before.progress ? 'placed' : next.progress.status === 'DELIVERED' ? 'delivered' : null
      if (kind) setCelebration({ orderId: next.id, kind, restaurant: next.restaurant_name ?? 'The restaurant', at: Date.now() })
    }
    current.current = summary
    setGroup(summary)
  }, [])

  const close = useCallback((message = '') => {
    current.current = undefined
    queue.current.clear()
    setGroup(undefined); setGroups(undefined); setMenu(undefined); setWanted({})
    setShare(''); setCopied(false); setText(''); setQuery(''); setSuggested(false)
    setRestaurantId(undefined); setLimit(PAGE); setCelebration(null); setError(message)
  }, [])

  async function perform(work: () => Promise<void>) {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true); setError('')
    try { await work() } catch (failure) { setError(explain(failure)) }
    finally { inFlight.current = false; setBusy(false); setWaiting('') }
  }

  const waking = useCallback(() => setWaiting('Waking the server. This can take up to a minute after a quiet spell. Please keep this page open.'), [])
  /** The server answers a repeated key with the first reply, so resending never acts twice. */
  const post = useCallback((id: string, body: { operation: string; [field: string]: unknown }) => {
    const command = { key: crypto.randomUUID(), ...body }
    const send = () => account<Group>(`/groups/${id}`, 'POST', token, command)
    return body.operation === 'confirm' ? send() : dependable(send, waking)
  }, [token, waking])
  const fetchGroup = useCallback((id: string) => account<Group>(`/groups/${id}`, 'GET', token), [token])

  // An invitation can arrive while the app is already open.
  useEffect(() => {
    const read = () => { const next = parseInvite(window.location.hash); if (next) { close(); setInvite(next) } }
    window.addEventListener('hashchange', read)
    return () => window.removeEventListener('hashchange', read)
  }, [close])

  useEffect(() => {
    if (hidden || group || groups) return
    let active = true
    const controller = new AbortController()
    dependable(() => account<GroupRef[]>('/groups', 'GET', token, undefined, controller.signal), () => { if (active) waking() }, controller.signal).then(async list => {
      if (!active) return
      setGroups(list); setUnreached(false)
      // Return to a basket in progress once. Afterwards the customer chooses.
      const recent = list.find(item => item.state !== 'PLACED')
      if (recent && !invite && !opened.current) show(await fetchGroup(recent.id))
      opened.current = true
    }).catch(failure => { if (active) { setGroups([]); setUnreached(true); setError(explain(failure)) } })
      .finally(() => { if (active && !inFlight.current) setWaiting('') })
    return () => { active = false; controller.abort() }
  }, [hidden, group, groups, invite, token, show, fetchGroup, waking])

  const groupId = group?.id
  // Nothing changes after a delivery or cancellation, so the page stops asking.
  const finished = ['DELIVERED', 'CANCELLED'].includes(group?.progress?.status ?? '')
  useEffect(() => {
    if (hidden || !groupId || finished) return
    let active = true
    let timer = 0
    let wait = REFRESH_MS
    const refresh = async () => {
      window.clearTimeout(timer)
      if (!document.hidden && !saving.current && !inFlight.current) {
        try {
          const next = await fetchGroup(groupId)
          if (!active) return
          show(next)
          wait = REFRESH_MS
        } catch (failure) {
          if (!active) return
          wait = Math.min(wait * 2, SLOWEST_REFRESH_MS)
          if (failure instanceof AccountError && failure.status === 404) { close('This group has ended. Start or join another one.'); return }
        }
      }
      if (active) timer = window.setTimeout(refresh, wait)
    }
    const visible = () => { if (!document.hidden) void refresh() }
    timer = window.setTimeout(refresh, REFRESH_MS)
    document.addEventListener('visibilitychange', visible)
    return () => { active = false; window.clearTimeout(timer); document.removeEventListener('visibilitychange', visible) }
  }, [hidden, groupId, finished, fetchGroup, show, close])

  // Search as the member types, after a short pause.
  useEffect(() => {
    const timer = window.setTimeout(() => { setQuery(text.trim()); setLimit(PAGE) }, 300)
    return () => window.clearTimeout(timer)
  }, [text])

  const unclear = profile.unknown_allergens.length > 0
  const open = group?.state === 'OPEN'
  const version = group?.version
  useEffect(() => {
    if (hidden || !groupId || !open) return
    const controller = new AbortController()
    const args = new URLSearchParams({ limit: String(limit) })
    if (query) args.set('query', query)
    else if (suggested) args.set('suggested', 'true')
    if (restaurantId) args.set('restaurant_id', restaurantId)
    account<Menu>(`/groups/${groupId}/menu?${args}`, 'GET', token, undefined, controller.signal)
      .then(next => { setMenu(next); setMenuError(''); if (next.cuisines.length) setCuisines(next.cuisines) })
      .catch(failure => { if (!controller.signal.aborted) setMenuError(explain(failure)) })
    return () => controller.abort()
  }, [hidden, groupId, open, version, query, suggested, restaurantId, limit, token])

  const reviewing = group?.owner && group.state === 'LOCKED'
  useEffect(() => {
    if (!reviewing) return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [reviewing])

  useEffect(() => {
    if (!celebration) return
    const timer = window.setTimeout(() => setCelebration(null), 6000)
    return () => window.clearTimeout(timer)
  }, [celebration])

  /** Each edit sets one member's own quantity, so it is safe to resend after someone else's change. */
  async function saveItem(id: string, quantity: number) {
    for (let attempt = 1; ; attempt++) {
      const latest = current.current
      if (!latest) return
      try {
        show(await post(latest.id, { operation: 'item', expected_version: latest.version, dish_id: id, quantity }))
        return
      } catch (failure) {
        if (!(failure instanceof AccountError) || failure.code !== 'cart_changed' || attempt === SAVE_ATTEMPTS) throw failure
        // Another member may be tapping quickly. A growing random pause lets both edits through.
        await new Promise(resolve => window.setTimeout(resolve, Math.random() * Math.min(1000, 100 * 2 ** attempt)))
        show(await fetchGroup(latest.id))
      }
    }
  }

  async function setItem(id: string, quantity: number) {
    queue.current.set(id, quantity)
    setWanted(Object.fromEntries(queue.current))
    if (saving.current) return
    saving.current = true
    setError('')
    try {
      while (queue.current.size) {
        const [[next, amount]] = queue.current
        await saveItem(next, amount)
        // Quick repeated taps leave only the newest amount to send.
        if (queue.current.get(next) === amount) queue.current.delete(next)
      }
    } catch (failure) {
      queue.current.clear()
      setError(explain(failure))
      const latest = current.current
      if (latest) await fetchGroup(latest.id).then(show).catch(() => undefined)
    } finally {
      saving.current = false
      setWanted({})
    }
  }

  async function command(operation: string, replacement?: Cart) {
    const latest = current.current
    if (!latest) return
    let next: Group
    try {
      next = await post(latest.id, {
        operation, expected_version: latest.version,
        ...(operation === 'confirm' && { action: latest.review?.action }),
        ...(replacement && { replace_cart: { cart_id: replacement.cart_id, expected_version: replacement.version } }),
      })
    } catch (failure) {
      setSecondOpen(false)
      await fetchGroup(latest.id).then(show).catch(() => undefined)
      if (failure instanceof AccountError && failure.code === 'cart_changed') throw new Error('Someone just changed the basket. Check it, then try again.')
      throw failure
    }
    show(next)
    // A reply that was lost took its link with it, because links are never stored. Make a new one.
    if (operation === 'invite' && !next.invite) next = await post(next.id, { operation, expected_version: next.version })
    if (next.invite) { setShare(`${window.location.origin}/#group=${next.id}:${next.invite}`); setCopied(false) }
    if (operation === 'revoke') setShare('')
    if (operation === 'preview' || operation === 'confirm' || operation === 'unlock') onCommerceChange()
    setSecondOpen(operation === 'confirm' && next.review?.stage === 2)
    // The review and live progress open at the top, wherever the basket was scrolled.
    if (next.state !== latest.state) heading.current?.scrollIntoView({ block: 'start' })
  }

  function create(event: FormEvent) {
    event.preventDefault()
    void perform(async () => {
      const amount = Math.round(Number(budget) * 100)
      // The same key goes with every retry, also after an error, so one group is ever created.
      if (creation.current?.budget !== amount) creation.current = { budget: amount, key: crypto.randomUUID() }
      const { key } = creation.current
      const made = await dependable(() => account<Group>('/groups', 'POST', token, { budget_paise: amount, key }), waking)
      creation.current = undefined
      show(made)
      try { await command('invite') }
      catch { throw new Error('Your group is ready, but its link could not be made. Choose “Create new link” to invite people.') }
    })
  }

  function join(target: { id: string; token: string }) {
    void perform(async () => {
      try {
        show(await post(target.id, { operation: 'join', expected_version: 1, token: target.token }))
      } catch (failure) {
        if (!(failure instanceof AccountError)) throw failure
        if (failure.code === 'city_conflict') throw new Error(`This group orders in another city. Change your profile city from ${profile.city} to match the host, then join again.`)
        if (failure.code !== 'already_member') throw failure
        show(await fetchGroup(target.id))
      }
      dismissInvite()
    })
  }

  function dismissInvite() {
    setInvite(null); setLink('')
    window.history.replaceState(null, '', '#group')
  }

  function submitLink(event: FormEvent) {
    event.preventDefault()
    const target = parseInvite(link)
    if (target) join(target)
    else setError('That is not a group invitation link. Paste the whole link the host sent you.')
  }

  async function copy() {
    try { await navigator.clipboard.writeText(share); setCopied(true) }
    catch { setError('Select the link and copy it manually.') }
  }

  const me = group?.members.find(member => member.self)
  const amount = (id: string) => wanted[id] ?? me?.items[id] ?? 0
  const count = group?.members.reduce((total, member) => total + Object.values(member.items).reduce((a, b) => a + b, 0), 0) ?? 0
  const updating = Object.keys(wanted).length > 0

  /** Clear the old list at once, so nobody adds from a restaurant they just left. */
  function browse(id?: string) {
    setRestaurantId(id); setMenu(undefined); setText(''); setQuery(''); setSuggested(false); setLimit(PAGE)
  }

  function dishRow(dish: MenuDish) {
    const quantity = amount(dish.id)
    return (
      <li key={dish.id} className="group-dish">
        <FoodPhoto dishName={dish.name} compact />
        <div className="group-dish-main">
          <strong>{dish.name}</strong>
          <span className="group-dish-meta"><DietBadge vegType={dish.veg_type} jain={dish.jain_friendly} /><span className="muted-copy">{dish.allergens?.length ? `Lists ${dish.allergens.join(', ').replaceAll('_', ' ')}` : 'No listed allergens'}</span></span>
          <span className="tabular group-dish-price">₹{dish.price.toLocaleString('en-IN')}</span>
        </div>
        {quantity > 0
          ? <Stepper name={dish.name} quantity={quantity} canAdd={dish.affordable || updating} onChange={next => void setItem(dish.id, next)} />
          : <button type="button" className="btn-primary btn-compact" disabled={!dish.affordable} aria-label={dish.affordable ? `Add ${dish.name}` : `${dish.name} is over budget`} onClick={() => void setItem(dish.id, 1)}>
            {dish.affordable ? <><Plus aria-hidden size={14} /><span>Add</span></> : 'Over budget'}
          </button>}
      </li>
    )
  }

  function renderStart() {
    return (
      <div className="group-start">
        {invite && (
          <article className="group-card group-invited">
            <h2><Users aria-hidden size={18} /> You’re invited to a group order</h2>
            <p className="muted-copy">Everyone adds dishes to one basket and the host checks out. Your diet, allergens and budget will apply to the group. Other members see your dishes, never your settings.</p>
            <div className="group-actions">
              <button type="button" className="btn-primary" disabled={busy} onClick={() => join(invite)}>{busy ? 'Joining…' : 'Join group'}</button>
              <button type="button" className="btn-ghost" disabled={busy} onClick={dismissInvite}>Not now</button>
            </div>
          </article>
        )}
        {Boolean(groups?.length) && (
          <article className="group-card">
            <h2>Your groups</h2>
            <ul className="group-list">{groups!.map(item => (
              <li key={item.id}><button type="button" className="group-pick" disabled={busy} onClick={() => void perform(async () => show(await fetchGroup(item.id)))}>
                <strong>{item.owner ? 'You’re hosting' : 'You joined'}</strong>
                <span className="muted-copy">{STATE_LABEL[item.state] ?? item.state} · open until {time(item.expires_at)}</span>
              </button></li>
            ))}</ul>
          </article>
        )}
        <form className="group-card" onSubmit={create} aria-busy={busy}>
          <h2>Start a group order</h2>
          <ol className="group-steps">
            <li>Create the group and share its link.</li>
            <li>Everyone adds dishes from one restaurant.</li>
            <li>You review and place one order.</li>
          </ol>
          <label>Group budget in rupees<input type="number" min="1" max="100000" step="1" required value={budget} onChange={event => setBudget(event.target.value)} /></label>
          {profile.budget != null && Number(budget) > profile.budget && <p className="inline-warn">Your saved budget of ₹{profile.budget.toLocaleString('en-IN')} also limits the group. Raise it in Account to spend more.</p>}
          <button className="btn-primary" type="submit" disabled={busy || unclear}>{busy ? 'Creating your group…' : 'Create group'}</button>
        </form>
        {!invite && (
          <form className="group-card" onSubmit={submitLink}>
            <h2>Join with a link</h2>
            <p className="muted-copy">Open the link a host sent you, or paste it here.</p>
            <label>Invitation link<input type="text" inputMode="url" required value={link} onChange={event => setLink(event.target.value)} placeholder="Paste an invitation link" /></label>
            <button type="submit" className="btn-soft" disabled={busy || unclear}>Join group</button>
          </form>
        )}
      </div>
    )
  }

  function renderInvite(view: Group) {
    const active = view.invitation_expires_at && Date.parse(view.invitation_expires_at) > Date.now()
    return (
      <article className="group-card group-invite">
        <h2><Link2 aria-hidden size={16} /> Invite people</h2>
        {share && active ? <>
          <div className="group-share">
            <input readOnly aria-label="Invitation link" value={share} onFocus={event => event.currentTarget.select()} />
            <button type="button" className="btn-primary" onClick={() => void copy()}>{copied ? <Check aria-hidden size={14} /> : <Copy aria-hidden size={14} />}<span>{copied ? 'Copied' : 'Copy link'}</span></button>
            {'share' in navigator && <button type="button" className="btn-soft" onClick={() => void navigator.share({ title: 'Join my Twiggy Genie group order', url: share }).catch(() => undefined)}><Share2 aria-hidden size={14} /><span>Share</span></button>}
          </div>
          <p className="muted-copy">Anyone with this link can join until {time(view.invitation_expires_at!)}.</p>
        </> : <p className="muted-copy">{active ? 'Your last link still works, but it is shown only once. A new link replaces it.' : 'There is no active link.'}</p>}
        <div className="group-actions">
          <button type="button" className="btn-ghost btn-compact" disabled={busy} onClick={() => void perform(() => command('invite'))}>Create new link</button>
          {active && <button type="button" className="btn-ghost btn-compact" disabled={busy} onClick={() => void perform(() => command('revoke'))}>Turn off link</button>}
        </div>
      </article>
    )
  }

  function renderBrowse() {
    const place = menu?.restaurant
    return (
      <div className="group-browse">
        <div className="group-browse-head">
          <h2>{place ? place.name : 'Pick a restaurant'}</h2>
          {place && !menu.fixed && <button type="button" className="btn-soft btn-compact" onClick={() => browse(undefined)}><ArrowLeft aria-hidden size={14} /><span>All restaurants</span></button>}
        </div>
        <p className="muted-copy">{place
          ? menu.fixed ? `${place.cuisine} · The first dish set the restaurant for this group. Remove every dish to switch.` : `${place.cuisine} · Every dish here suits the whole group.`
          : 'Everything shown suits the whole group’s diets and listed allergens. The first dish added sets the restaurant.'}</p>
        <div className="search-input-wrap">
          <Search aria-hidden size={16} />
          <input type="search" aria-label="Search group menu" value={text} maxLength={80} onChange={event => setText(event.target.value)} placeholder={place ? `Search ${place.name}` : 'Search restaurants, dishes or cuisines'} />
        </div>
        {!place && menu && (
          <div className="group-chips" role="group" aria-label="Quick filters">
            <button type="button" className={`group-chip ${suggested && !query ? 'is-active' : ''}`} aria-pressed={suggested && !query} onClick={() => { setText(''); setQuery(''); setSuggested(on => !on || Boolean(query)) }}>Good for now</button>
            {cuisines.map(cuisine => (
              <button key={cuisine} type="button" className={`group-chip ${text === cuisine ? 'is-active' : ''}`} aria-pressed={text === cuisine} onClick={() => setText(text === cuisine ? '' : cuisine)}>{cuisine}</button>
            ))}
          </div>
        )}
        {menuError && !group?.needs_clarification && <p className="inline-alert" role="alert">{menuError}</p>}
        {!menu && !menuError && <p className="muted-copy" role="status">Finding dishes for everyone…</p>}
        {menu && !menu.restaurants.length && (
          <div className="empty-state">
            <p>{query ? `Nothing for “${query}” suits everyone.` : 'No open restaurant suits everyone right now.'}</p>
            {(query || suggested) && <button type="button" className="btn-soft btn-compact" onClick={() => { setText(''); setSuggested(false) }}>Show everything</button>}
          </div>
        )}
        {place
          ? <ul className="group-dishes">{menu.restaurants[0]?.dishes.map(dishRow)}</ul>
          : <div className="group-restaurants">{menu?.restaurants.map(({ restaurant, matching, dishes }) => (
            <article key={restaurant.id} className="group-card group-restaurant" aria-label={restaurant.name}>
              <div className="group-restaurant-head">
                <div><h3>{restaurant.name}</h3><p className="muted-copy">{restaurant.cuisine} · <Star aria-hidden size={11} fill="currentColor" /> {restaurant.rating}</p></div>
                <button type="button" className="btn-soft btn-compact" aria-label={`View ${restaurant.name} menu`} onClick={() => browse(restaurant.id)}>View menu</button>
              </div>
              <ul className="group-dishes">{dishes.map(dishRow)}</ul>
              {matching > dishes.length && <p className="muted-copy">{matching - dishes.length} more {query ? 'matching' : 'suitable'} on the menu</p>}
            </article>
          ))}</div>}
        {!place && menu?.more && <button type="button" className="btn-soft group-more" onClick={() => setLimit(size => Math.min(60, size + PAGE))}>Show more restaurants</button>}
        <p className="view-footnote">Only listed allergens are checked. Cross-contact is unknown. Photos are representative.</p>
      </div>
    )
  }

  function renderBasket(view: Group) {
    return (
      <article ref={basket} className="group-card group-basket" aria-label="Shared basket">
        <div className="group-browse-head">
          <h2><ShoppingBag aria-hidden size={16} /> Shared basket</h2>
          <span className="muted-copy" role="status">{updating ? 'Saving…' : plural(view.members.length, 'member')}</span>
        </div>
        {view.restaurant_name && <p className="cart-restaurant"><strong>{view.restaurant_name}</strong></p>}
        {view.needs_clarification ? !unclear && <p className="inline-warn" role="alert">{GROUP_MESSAGES.allergen_unknown}</p>
          : view.blocked && <p className="inline-warn" role="alert">This basket no longer suits everyone, because a profile or the menu changed. Remove the affected dishes to continue.</p>}
        {view.members.map(member => (
          <section key={member.alias} className="group-member" aria-label={memberName(member)}>
            <div className="group-member-heading"><strong>{memberName(member)}</strong><span className="tabular">{formatRupees(member.subtotal_paise)}</span></div>
            {!Object.keys(member.items).length && <p className="muted-copy">{member.self && view.state === 'OPEN' ? 'Add your first dish.' : 'No dishes yet'}</p>}
            {Object.entries(member.items).map(([id, saved]) => {
              const item = view.item_details?.[id]
              const quantity = member.self ? amount(id) : saved
              const name = item?.name ?? 'Unavailable dish'
              return quantity > 0 && <div key={id} className="group-line">
                <span>{name}</span>
                {member.self && view.state === 'OPEN'
                  ? <Stepper name={name} quantity={quantity} canAdd={Boolean(item)} onChange={next => void setItem(id, next)} />
                  : <span className="tabular">× {quantity}</span>}
                <span className="tabular group-line-price">{item && formatRupees(item.unit_paise * quantity)}</span>
              </div>
            })}
          </section>
        ))}
        <div className="group-total"><strong>Total</strong><strong className="tabular">{formatRupees(view.total_paise)}</strong></div>
        <p className="muted-copy tabular">Group budget {formatRupees(view.budget_paise)}. The total also stays within every member’s saved budget.</p>
        {view.state === 'OPEN' && (view.owner ? <>
          {count > 0 && destination}
          {cart?.restaurant && cart.lines.length > 0 && <p className="muted-copy">Your own cart from {cart.restaurant.name} will be replaced when you check out.</p>}
          <button type="button" className="btn-primary group-checkout" disabled={busy || updating || !cart || view.blocked || !count || !hasDestination} onClick={() => void perform(async () => {
            const own = await account<Cart>('/cart', 'GET', token)
            if (own.restaurant && own.lines.length) setReplaceCart(own)
            else await command('preview')
          })}>Review and check out</button>
          <p className="muted-copy">{!count ? 'Add a dish to check out.' : !hasDestination ? 'Choose a delivery address to check out.' : 'Reviewing locks the basket. Nothing is ordered until you confirm.'}</p>
        </> : <p className="group-wait">The host checks out for everyone. Changes appear here within seconds.</p>)}
        {view.state === 'LOCKED' && !view.owner && <p className="group-wait"><Lock aria-hidden size={14} /> The host is reviewing the order. The basket is locked.</p>}
      </article>
    )
  }

  function renderReview(view: Group) {
    const review = view.review
    const left = review ? Math.max(0, Math.ceil((Date.parse(review.quote.expires_at) - now) / 1000)) : 0
    const second = review?.stage === 2
    return (
      <article className="group-card group-review" aria-label="Host checkout">
        <h2><Lock aria-hidden size={16} /> {second ? 'Confirm once more' : 'Review the group order'}</h2>
        <p className="muted-copy">The basket is locked while you check out. Nothing is ordered until you confirm.</p>
        {review && <>
          <ul className="review-lines">{review.quote.cart.lines.map(line => (
            <li key={line.dish.id} className="tabular checkout-line"><span>{line.quantity} × {line.dish.name}</span><span>{formatRupees(line.subtotal_paise)}</span></li>
          ))}
            <li className="tabular checkout-line"><strong>Total</strong><strong>{formatRupees(review.quote.cart.total_paise)}</strong></li>
          </ul>
          <p className="muted-copy tabular">{formatEta(review.quote.cart.eta)}. This demo speeds it up to about 2 minutes.</p>
          <p className="muted-copy">Delivers to {placeName(review.quote.destination)}</p>
          <p className="muted-copy tabular">{review.quote.approvals_required > 1 && `Orders above ₹2,000 need two approvals. ${second ? 'First approval recorded. ' : ''}`}{left ? `Review expires in ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}.` : 'This review has expired. Unlock the basket and review again.'}</p>
          <button type="button" className="btn-primary group-checkout" disabled={busy || !left} onClick={() => second ? setSecondOpen(true) : void perform(() => command('confirm'))}>
            {second ? 'Confirm again' : 'Confirm simulated order'} · {formatRupees(review.quote.cart.total_paise)}
          </button>
        </>}
        <button type="button" className="btn-soft" disabled={busy} onClick={() => void perform(() => command('unlock'))}>Unlock basket</button>
      </article>
    )
  }

  const placed = group?.state === 'PLACED'
  return (
    <section id="group-section" className="view-surface view-wide group-view" aria-label="Group ordering" hidden={hidden}>
      {!hidden && replaceCart?.restaurant && group && <CartSwitchDialog from={replaceCart.restaurant.name}
        count={replaceCart.lines.reduce((total, line) => total + line.quantity, 0)}
        destination={`the group basket from ${group.restaurant_name ?? 'your selected restaurant'}`}
        confirm={async () => { await command('preview', replaceCart); setReplaceCart(undefined) }}
        cancel={() => setReplaceCart(undefined)} />}
      {!hidden && secondOpen && group?.review && <ConfirmDialog title="Second approval"
        message={`This group order is ${formatRupees(group.review.quote.cart.total_paise)}, above ₹2,000. Place this simulated order?`}
        confirmLabel={`Approve ${formatRupees(group.review.quote.cart.total_paise)}`} busy={busy}
        onCancel={() => setSecondOpen(false)} onConfirm={() => void perform(() => command('confirm'))} />}
      <div ref={heading} className="view-header">
        <div>
          <h1 className="view-title">Group order</h1>
          <p className="muted-copy">{group ? 'One basket, one restaurant, one simulated delivery.' : 'Order together from one restaurant. Everyone signs in and picks their own dishes.'}</p>
        </div>
        {group && <div className="view-header-actions">
          <span className="badge badge-accent">{group.progress?.status === 'DELIVERED' ? 'Delivered' : STATE_LABEL[group.state] ?? group.state}</span>
          <button type="button" className="btn-soft btn-compact" disabled={busy || updating} onClick={() => close()}>All groups</button>
        </div>}
      </div>
      {!hidden && celebration && <OrderCelebration celebration={celebration} />}
      <AllergyNotice profile={profile} onFix={onFixAllergy}>You can’t join or add to a group order until you clarify it.</AllergyNotice>
      {waiting && <p className="inline-wait" role="status"><span className="loader" aria-hidden="true" />{waiting}</p>}
      {error && <p className="inline-alert" role="alert">{error}{unreached && !group && <> <button type="button" className="btn-soft btn-compact" onClick={() => { setError(''); setGroups(undefined) }}>Try again</button></>}</p>}
      {!group ? renderStart() : (
        <div className="group-layout">
          <div className="group-main">
            {group.owner && open && renderInvite(group)}
            {placed && group.progress && <article className="group-card group-placed">
              <h2>{group.progress.status === 'DELIVERED' ? 'Your group order arrived' : group.progress.status === 'CANCELLED' ? 'The host cancelled this order' : 'Your group order is in progress'}</h2>
              <OrderProgress order={group.progress} active={!hidden} />
              {group.receipt && <button type="button" className="btn-soft" onClick={() => onTrackOrder(group.receipt!.order_id)}>Open in Orders</button>}
            </article>}
            {open && renderBrowse()}
            {reviewing && renderReview(group)}
            {group.state === 'LOCKED' && !group.owner && <article className="group-card"><h2><Lock aria-hidden size={16} /> The host is checking out</h2><p className="muted-copy">Live order progress appears here once the order is placed.</p></article>}
          </div>
          {renderBasket(group)}
          {open && <button type="button" className="group-jump" onClick={() => basket.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })}>
            <ShoppingBag aria-hidden size={16} /><span>{count ? `${plural(count, 'item')} · ${formatRupees(group.total_paise)}` : 'Basket is empty'}</span><strong>View basket</strong>
          </button>}
        </div>
      )}
    </section>
  )
}
