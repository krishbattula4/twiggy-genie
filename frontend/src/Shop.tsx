import { useEffect, useState, type FormEvent } from 'react'
import { ShoppingBag } from 'lucide-react'
import { account, AccountError } from './api'
import type { Session } from './Account'
import { Genie } from './Genie'

type Dish = { id: string; name: string; price: number; allergens: string[] | null;
  veg_type: string; jain_friendly: boolean; spice_level: number }
type Restaurant = { id: string; name: string; cuisine: string; rating: number }
type Estimate = { total_minutes: number | null }
export type Page = { matches: { restaurant: Restaurant; dish: Dish; eta: Estimate; orderable: boolean }[];
  next_offset: number | null; restaurant: Restaurant | null }
export type Cart = { version: number; cart_id: string; restaurant: Restaurant | null;
  total_paise: number; blockers: string[]; eta: Estimate | null;
  lines: { dish: Dish; quantity: number; unit_paise: number; subtotal_paise: number; blockers: string[] }[] }
export type Preview = { cart: Cart; expires_at: string; approvals_required: number;
  destination: { city: string; source: string; address_text: string | null } }

const price = (paise: number) => '₹' + (paise / 100).toLocaleString('en-IN')
const eta = (value?: Estimate | null) => value?.total_minutes == null
  ? 'ETA unavailable' : `Estimated ${value.total_minutes} min · simulated`

function warning(error: unknown) {
  if (error instanceof AccountError) {
    return error.status === 401 ? 'Sign in again to continue.' : error.message
  }
  return 'Connection interrupted. Refresh your cart before retrying.'
}

export function Shop({ session }: { session: Session }) {
  const { token, profile } = session
  const [page, setPage] = useState<Page>()
  const [cart, setCart] = useState<Cart>()
  const [quote, setQuote] = useState<Preview>()
  const [query, setQuery] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [reload, setReload] = useState(0)
  const refresh = () => { setQuery(''); setReload(n => n + 1) }

  useEffect(() => {
    let active = true
    setBusy(true)
    setQuote(undefined)
    setError('')
    const load = async () => {
      try {
        const current = await account<Cart>('/cart', 'GET', token)
        if (active) setCart(current)
        const restaurants = await account<Page>('/restaurants', 'GET', token)
        if (active) setPage(restaurants)
      } catch (e) {
        if (active) setError(warning(e))
      } finally {
        if (active) setBusy(false)
      }
    }
    void load()
    return () => { active = false }
  }, [token, reload])

  async function run(work: () => Promise<void>) {
    setBusy(true)
    setError('')
    setQuote(undefined)
    try { await work() } catch (e) { setError(warning(e)) } finally { setBusy(false) }
  }

  function browse(menu?: string, offset = 0, text = '') {
    void run(async () => {
      const args = new URLSearchParams({ query: text, offset: String(offset) })
      const path = menu ? '/'+menu+'/menu' : ''
      const data = await account<Page>(`/restaurants${path}?${args}`, 'GET', token)
      setPage(data)
      setQuery(text)
    })
  }

  function edit(method: 'POST' | 'PUT' | 'DELETE', id?: string, quantity = 1) {
    void run(async () => {
      const guard = { expected_version: cart!.version, idempotency_key: crypto.randomUUID() }
      const path = method === 'POST' ? '/items' : id ? '/items/'+id : ''
      const options = method === 'DELETE'
        ? `?expected_version=${guard.expected_version}&idempotency_key=${guard.idempotency_key}` : ''
      setCart(await account<Cart>(`/cart${path}${options}`, method, token, method === 'DELETE'
        ? undefined : { ...guard, quantity, ...(method === 'POST' && { dish_id: id }) }))
    })
  }

  function destination(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    void run(async () => {
      await account('/addresses', 'POST', token, {
        city: profile.city, address_text: data.get('address'),
        lat: Number(data.get('lat')), lng: Number(data.get('lng')),
      })
      refresh()
    })
  }

  const menu = page?.restaurant
  return <>
    <Genie token={token} cart={cart} onCart={value => { setCart(value); setQuote(undefined) }} />
    <section className="shop">
      <h1>{menu?.name ?? 'Restaurants'}</h1>
      <p>{profile.city} · {profile.diet} · {profile.budget ? 'Budget ₹'+profile.budget : 'No saved budget'}</p>
      <p>Only listed allergens are checked. Cross-contact is unknown.</p>
      <fieldset disabled={busy}>
        {menu && <button onClick={() => browse()}>All restaurants</button>}
        <form onSubmit={e => { e.preventDefault(); browse(menu?.id, 0, query) }}>
          <input aria-label="Search menu or restaurants" type="search" maxLength={80}
            value={query} onChange={e => setQuery(e.target.value)} placeholder="Search by name" />
          <button>Search</button>
        </form>
        {busy && <p>Loading…</p>}
        {page && !page.matches.length && <p>No matches for these filters.</p>}
        {page?.matches.map(({ restaurant, dish, eta: estimate, orderable }) =>
          <article key={dish.id}>
            <h2>{menu ? dish.name : restaurant.name}</h2>
            <p>{menu ? dish.id : restaurant.cuisine + ' · ★ ' + restaurant.rating}</p>
            <p>{!menu && dish.name + ' · '}₹{dish.price} · {dish.veg_type}{dish.jain_friendly && ' · Jain-friendly'}</p>
            <p>Listed allergens — {dish.allergens?.join(', ') || 'none listed'}</p>
            <p>{eta(estimate)}</p>
            {menu
              ? <button disabled={!orderable || !cart} onClick={() => edit('POST', dish.id)}>
                {orderable ? 'Add ' + dish.id : 'Unavailable'}</button>
              : <button onClick={() => browse(restaurant.id)}>View menu</button>}
          </article>)}
        {page && page.next_offset !== null &&
          <button onClick={() => browse(menu?.id, page.next_offset!, query)}>Next page</button>}
      </fieldset>
    </section>
    <aside className="shop" aria-label="Order details">
      <h2><ShoppingBag aria-hidden /> Cart</h2>
      {error && <p aria-live="assertive">{error}</p>}
      <fieldset disabled={busy}>
        <button onClick={refresh}>Refresh cart</button>
        {cart?.lines.length === 0 && <p>Your cart is empty.</p>}
        {cart?.lines.map(({ dish, quantity, subtotal_paise, blockers }) =>
          <article key={dish.id}>
            <h2>{dish.name} · {dish.id}</h2>
            <p>{quantity} × ₹{dish.price} = {price(subtotal_paise)}</p>
            {blockers.length > 0 && <p>{blockers.join(', ').replaceAll('_', ' ')}</p>}
            <button aria-label={'Decrease '+dish.id} disabled={quantity <= 1}
              onClick={() => edit('PUT', dish.id, quantity - 1)}>−</button>
            <button aria-label={'Increase '+dish.id} disabled={quantity >= 99}
              onClick={() => edit('PUT', dish.id, quantity + 1)}>+</button>
            <button onClick={() => edit('DELETE', dish.id)}>Remove</button>
          </article>)}
        {cart && cart.lines.length > 0 && <>
          <strong>Total {price(cart.total_paise)}</strong>
          <p>{eta(cart.eta)}</p>
          {cart.blockers.length > 0 && <p>Check before preview — {cart.blockers.join(', ').replaceAll('_', ' ')}</p>}
          {cart.blockers.includes('destination_missing') &&
            <form onSubmit={destination}>
              <p>Add your own pin in {profile.city}. Coordinates are unverified. Simulation only.</p>
              <label>Destination label<input name="address" required maxLength={300} /></label>
              <label>Latitude<input name="lat" type="number" min={-90} max={90} step="any" required /></label>
              <label>Longitude<input name="lng" type="number" min={-180} max={180} step="any" required /></label>
              <button>Save destination</button>
            </form>}
          <button onClick={() => edit('DELETE')}>Clear cart</button>
          <button disabled={cart.blockers.length > 0} onClick={() => run(async () => {
            const result = await account<Preview>('/orders/preview', 'POST', token,
              { expected_version: cart.version, idempotency_key: crypto.randomUUID() })
            setCart(result.cart)
            setQuote(result)
          })}>Preview order</button>
        </>}
      </fieldset>
      {quote && <article>
        <h2>Simulated preview · {price(quote.cart.total_paise)}</h2>
        <p>{quote.destination.address_text ?? 'Simulated destination'} · {quote.destination.city}</p>
        <p>{quote.approvals_required} approval(s) required. Expires at {new Date(quote.expires_at).toLocaleTimeString()}.</p>
        <p>No order has been placed. Checkout is unavailable.</p>
      </article>}
    </aside>
  </>
}
