import { useEffect, useRef, useState, type FormEvent } from 'react'
import { account, type CustomerSession, formatRupees, type Cart, type Match, type Page, type Preview } from './api'
import { CartSwitchDialog } from './components/CartSwitchDialog'
import { FoodPhoto } from './components/FoodPhoto'

type GroupRef = { id: string; owner: boolean; state: string; expires_at: string }
type Group = GroupRef & {
  blocked?: boolean
  version: number; total_paise: number; budget_paise: number; invitation_expires_at?: string | null
  restaurant_id?: string | null; restaurant_name?: string | null
  item_details?: Record<string, { name: string; unit_paise: number }>
  members: { alias: string; self: boolean; items: Record<string, number>; subtotal_paise: number }[]
  review?: { action: string; stage: number; quote: Preview }
  receipt?: { order_id: string }
  invite?: string
}
const expiry = (value?: string | null) => value ? new Date(value).toLocaleString('en-IN') : 'Unavailable'

export function GroupOrder({ token, cart, onCommerceChange, onTrackOrder }: { token: CustomerSession; cart?: Cart; onCommerceChange: () => void; onTrackOrder: (orderId: string) => void }) {
  const [group, setGroup] = useState<Group>()
  const [groups, setGroups] = useState<GroupRef[]>([])
  const [budget, setBudget] = useState('500')
  const [link, setLink] = useState(window.location.hash.startsWith('#group=') ? window.location.href : '')
  const [share, setShare] = useState('')
  const [copied, setCopied] = useState(false)
  const [query, setQuery] = useState('')
  const [results, setResults] = useState<Page>()
  const [dish, setDish] = useState<{ id: string; name: string }>()
  const [quantity, setQuantity] = useState('1')
  const [replaceCart, setReplaceCart] = useState<Cart>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now())
  const inFlight = useRef(false)
  async function refreshGroups() { setGroups(await account<GroupRef[]>('/groups', 'GET', token)) }
  useEffect(() => {
    let active = true
    account<GroupRef[]>('/groups', 'GET', token).then(list => { if (active) setGroups(list) })
      .catch(() => { if (active) setError('Could not load your groups.') })
    return () => { active = false }
  }, [token])
  useEffect(() => {
    if (!group) return
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [group?.id])
  async function perform(work: () => Promise<void>) {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true); setError('')
    try { await work() } catch (e) { setError(e instanceof Error ? e.message : 'Request failed. Refresh before retrying.') }
    finally { inFlight.current = false; setBusy(false) }
  }
  function showGroup(next: Group) {
    const summary = { ...next }
    delete summary.invite
    setGroup(summary)
    const ref = { id: summary.id, owner: summary.owner, state: summary.state, expires_at: summary.expires_at }
    setGroups(current => [ref, ...current.filter(item => item.id !== next.id)])
  }
  function clearSelection() { setShare(''); setResults(undefined); setDish(undefined); setQuery(''); setCopied(false) }
  async function openGroup(id: string) {
    showGroup(await account<Group>(`/groups/${encodeURIComponent(id)}`, 'GET', token))
    clearSelection(); setLink(''); window.history.replaceState(null, '', '#account')
  }
  function readLink() {
    const url = new URL(link)
    if (url.origin !== window.location.origin || !url.hash.startsWith('#group=')) throw new Error('Use a group invitation for this site.')
    const [id, invite] = url.hash.slice(7).split(':')
    if (!/^[a-f0-9-]{36}$/.test(id)) throw new Error('Invalid group link.')
    return { id, invite }
  }
  async function command(operation: string, item?: { id: string; quantity: number }, replacement?: Cart) {
    if (!group) return
    const next = await account<Group>(`/groups/${group.id}`, 'POST', token, {
      operation, expected_version: group.version, key: crypto.randomUUID(),
      ...(item && { dish_id: item.id, quantity: item.quantity }),
      ...(operation === 'confirm' && { action: group.review?.action }),
      ...(replacement && { replace_cart: { cart_id: replacement.cart_id, expected_version: replacement.version } }),
    })
    showGroup(next)
    if (operation === 'preview' || operation === 'confirm' || operation === 'unlock') onCommerceChange()
    if (next.invite) { setShare(`${window.location.origin}/#group=${next.id}:${next.invite}`); setCopied(false) }
    if (operation === 'revoke') { setShare(''); setCopied(false) }
  }
  async function search(menu?: string, text = query, offset = 0) {
    const args = new URLSearchParams({ query: text, availability: 'open', offset: String(offset) })
    setResults(await account<Page>(`/restaurants${menu ? '/' + encodeURIComponent(menu) + '/menu' : ''}?${args}`, 'GET', token))
  }
  function pick(match: Match) {
    setDish({ id: match.dish.id, name: match.dish.name })
    setQuantity(String(group?.members.find(m => m.self)?.items[match.dish.id] ?? 1))
  }
  function submitItem(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!dish) return
    void perform(() => command('item', { id: dish.id, quantity: Number(quantity) }))
  }
  return <section className="panel group-panel" aria-label="Group ordering">
    {replaceCart?.restaurant && group && <CartSwitchDialog from={replaceCart.restaurant.name}
      count={replaceCart.lines.reduce((total, line) => total + line.quantity, 0)}
      destination={`the group basket from ${group.restaurant_name ?? 'your selected restaurant'}`}
      confirm={async () => { await command('preview', undefined, replaceCart); setReplaceCart(undefined) }}
      cancel={() => setReplaceCart(undefined)} />}
    <div className="section-head"><h2 className="panel-heading">Group ordering</h2>{group && <span className="badge badge-accent">{group.state}</span>}</div>
    <p className="muted-copy">Each participant signs in. Shared dishes follow the strictest diet, combined exclusions and budget limits. Listed allergens do not verify cross-contact.</p>
    <fieldset disabled={busy} className="group-fields">
      <div className="group-setup">
        <form className="group-form" onSubmit={event => { event.preventDefault(); void perform(async () => {
          showGroup(await account<Group>('/groups', 'POST', token, { budget_paise: Math.round(Number(budget) * 100) }))
          clearSelection()
        }) }}>
          <h3>Create a group</h3>
          <label>Group budget in rupees<input type="number" min="1" max="100000" step="0.01" required value={budget} onChange={e => setBudget(e.target.value)} /></label>
          <button className="btn-primary" type="submit">Create group</button>
        </form>
        <form className="group-form" onSubmit={event => { event.preventDefault(); void perform(async () => {
          const { id, invite } = readLink()
          if (!invite) throw new Error('Invitation token is missing.')
          showGroup(await account<Group>(`/groups/${id}`, 'POST', token, { operation: 'join', expected_version: 1, key: crypto.randomUUID(), token: invite }))
          clearSelection(); setLink(''); window.history.replaceState(null, '', '#account')
        }) }}>
          <h3>Join a group</h3>
          <label>Shared invitation link<input type="url" required value={link} onChange={e => setLink(e.target.value)} placeholder="Paste an invitation link" /></label>
          <div className="group-actions"><button type="submit" className="btn-primary">Join group</button>
            <button type="button" className="btn-soft" disabled={!link} onClick={() => void perform(() => openGroup(readLink().id))}>Open joined group</button></div>
        </form>
      </div>
      {groups.length > 0 && <div className="group-actions">
        <label>Your groups<select value={group?.id ?? ''} onChange={e => void perform(() => openGroup(e.target.value))}>
          <option value="" disabled>Choose a group</option>
          {groups.map((item, i) => <option key={item.id} value={item.id}>{item.owner ? 'Hosted' : 'Joined'} group {i + 1} · {item.state} · {expiry(item.expires_at)}</option>)}
        </select></label>
        <button type="button" className="btn-soft" onClick={() => void perform(refreshGroups)}>Refresh groups</button>
      </div>}
      {group && Date.parse(group.expires_at) <= now && <p className="inline-warn">This group has expired. Create or join another group.</p>}
      {group && !(Date.parse(group.expires_at) <= now) && <>
        <div className="group-summary">
          <div><p className="muted-copy">Shared cart total</p><strong className="tabular">{formatRupees(group.total_paise)}</strong></div>
          <div><p className="muted-copy">Requested group cap</p><strong>{group.budget_paise != null ? formatRupees(group.budget_paise) : 'Refresh group'}</strong></div>
          <div><p className="muted-copy">Expires</p><strong>{expiry(group.expires_at)}</strong></div>
        </div>
        <p className="muted-copy">{group.restaurant_name ?? 'No restaurant selected'} · {group.members.length} participant(s). A stricter member budget may reduce the available total.</p>
        {group.blocked && <p className="inline-warn" role="status">The basket no longer meets the shared restrictions. Refresh, unlock if needed and remove affected contributions before reviewing again.</p>}
        <button type="button" className="btn-soft" onClick={() => void perform(async () => showGroup(await account<Group>(`/groups/${group.id}`, 'GET', token)))}>Refresh group</button>
        <h3>Members and contributions</h3>
        <div className="group-members">{group.members.map(m => <article key={m.alias} className="group-member">
          <div className="group-member-heading"><strong>{m.alias}{m.self ? ' (you)' : ''}</strong><strong className="tabular">{formatRupees(m.subtotal_paise)}</strong></div>
          {!Object.keys(m.items).length && <p className="muted-copy">No items</p>}
          {Object.entries(m.items).map(([id, qty]) => <div key={id} className="group-item-line">
            <span>{group.item_details?.[id]?.name ?? 'Item details unavailable'} × {qty}</span>
            {group.item_details?.[id] && <span className="tabular">{formatRupees(group.item_details[id].unit_paise * qty)}</span>}
            {m.self && group.state === 'OPEN' && <div className="group-actions"><button type="button" className="btn-soft btn-compact" onClick={() => { setDish({ id, name: group.item_details?.[id]?.name ?? 'Selected item' }); setQuantity(String(qty)) }}>Edit quantity</button>
              <button type="button" className="btn-ghost btn-compact" onClick={() => void perform(() => command('item', { id, quantity: 0 }))}>Remove</button></div>}
          </div>)}
        </article>)}</div>
        {group.state === 'OPEN' && <>
          <h3>Choose your dishes</h3>
          {group.restaurant_name && <p className="muted-copy">Add items from {group.restaurant_name} while the shared basket has contributions.</p>}
          <form className="search-form" onSubmit={event => { event.preventDefault(); void perform(() => search(results?.restaurant?.id)) }}>
            <input aria-label="Search group catalog" value={query} onChange={e => setQuery(e.target.value)} maxLength={80} placeholder="Search dishes or restaurants" />
            <button className="btn-primary" type="submit">Search dishes</button>
          </form>
          <div className="group-actions">
            {results?.restaurant && <button type="button" className="btn-soft" onClick={() => { setQuery(''); void perform(() => search(undefined, '')) }}>All restaurants</button>}
            <button type="button" className="btn-soft" onClick={() => void perform(async () => {
              const data = await account<{ recommendations: { match: Match }[] }>('/recommendations/now', 'GET', token)
              setResults({ matches: data.recommendations.map(r => r.match), restaurant: null, next_offset: null })
            })}>Suggestions for this time</button>
          </div>
          <p className="muted-copy">Time suggestions use catalog hours and meal-time heuristics. Every group edit rechecks the current profiles. Generated representative images may differ from the dish.</p>
          {results && !results.matches.length && <p className="muted-copy">No eligible dishes found.</p>}
          <div className="group-options">{results?.matches.map(m => {
            const differentRestaurant = Boolean(group.restaurant_id && group.restaurant_id !== m.restaurant.id)
            return <article className="group-option" key={m.dish.id}>
            <FoodPhoto dishName={m.dish.name} compact />
            <div><strong>{m.dish.name}</strong><p className="muted-copy">{m.restaurant.name} · {formatRupees(m.dish.price * 100)}</p></div>
            <div className="group-actions"><button type="button" className="btn-soft btn-compact" disabled={!m.orderable || differentRestaurant} onClick={() => pick(m)}>{differentRestaurant ? 'Different restaurant' : `Choose ${m.dish.name}`}</button>
              {!results.restaurant && <button type="button" className="btn-ghost btn-compact" onClick={() => { setQuery(''); void perform(() => search(m.restaurant.id, '')) }}>View menu</button>}</div>
          </article>})}</div>
          {results?.next_offset != null && <button type="button" className="btn-soft" onClick={() => void perform(() => search(results.restaurant?.id, query, results.next_offset!))}>Next page</button>}
          {dish && <form className="group-form" onSubmit={submitItem}>
            <strong>{dish.name}</strong><label>Your quantity (0 removes)<input type="number" min="0" max="99" required value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
            <button type="submit" className="btn-primary">Update my items</button>
          </form>}
          {group.owner && <div className="group-host">
            <h3>Host controls</h3>
            <p className="muted-copy">{group.invitation_expires_at ? `Invitation expires ${expiry(group.invitation_expires_at)}.` : 'No invitation created.'} Links can be revoked or replaced.</p>
            <div className="group-actions"><button type="button" className="btn-soft" onClick={() => void perform(() => command('invite'))}>Create invitation</button>
              <button type="button" className="btn-soft" disabled={!group.invitation_expires_at} onClick={() => void perform(() => command('revoke'))}>Revoke invitation</button></div>
            {share && <label>Copy this invitation once<input readOnly value={share} onFocus={e => e.currentTarget.select()} /></label>}
            {share && <button type="button" className="btn-soft" onClick={() => void navigator.clipboard.writeText(share).then(() => setCopied(true)).catch(() => setError('Select and copy the invitation link manually.'))}>{copied ? 'Copied' : 'Copy invitation'}</button>}
            <p className="muted-copy">Review imports the group basket into your cart and locks membership. Choose a destination first.</p>
            {cart?.restaurant && <p className="muted-copy">Your current cart is from {cart.restaurant.name}. Review requires replacing its contents.</p>}
            <button type="button" className="btn-primary" disabled={!cart || group.blocked || group.total_paise === 0} onClick={() => void perform(async () => {
              const current = await account<Cart>('/cart', 'GET', token)
              if (current.restaurant && current.lines.length) setReplaceCart(current)
              else await command('preview')
            })}>Lock and review group</button>
          </div>}
        </>}
        {group.owner && group.state === 'LOCKED' && <div className="review-card">
          <h3>Host checkout</h3>
          {group.review && <>
            {group.review.quote.cart.lines.map((line, i) => <p key={i}>{line.dish.name} × {line.quantity}: {formatRupees(line.subtotal_paise)}</p>)}
            <p>Destination: {group.review.quote.destination.address_text ?? 'Simulated city destination'} · {group.review.quote.destination.city}</p>
            <p>Simulated total {formatRupees(group.review.quote.cart.total_paise)} · approval {group.review.stage} of {group.review.quote.approvals_required} · expires {expiry(group.review.quote.expires_at)}</p>
            <button type="button" className="btn-primary" disabled={Date.parse(group.review.quote.expires_at) <= now} onClick={() => void perform(() => command('confirm'))}>{group.review.stage === 2 ? 'Confirm this amount again' : 'Confirm simulated group order'}</button>
          </>}
          <button type="button" className="btn-soft" onClick={() => void perform(() => command('unlock'))}>Unlock group</button>
          <p className="muted-copy">Unlocking keeps the imported basket in your cart.</p>
        </div>}
        {group.receipt && <div className="group-actions">
          <p className="muted-copy" role="status">Simulated group order placed. Track it from Orders.</p>
          <button type="button" className="btn-primary" onClick={() => onTrackOrder(group.receipt!.order_id)}>Track group order</button>
        </div>}
      </>}
      {busy && <p className="muted-copy" role="status">Updating group…</p>}
    </fieldset>
    {error && <p className="inline-alert" role="alert">{error}</p>}
  </section>
}
