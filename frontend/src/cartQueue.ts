import { useCallback, useMemo, useRef, useState } from 'react'
import { account, AccountError, interrupted, type Cart, type CustomerSession, type Dish, type Restaurant } from './api'

/** One thing the customer asked for. `seen` is the cart they agreed to replace. */
export type CartChange =
  | { kind: 'add'; dish: Dish; restaurant: Restaurant }
  | { kind: 'set'; id: string; quantity: number }
  | { kind: 'remove'; id: string }
  | { kind: 'clear' }
  | { kind: 'switch'; dish: Dish; restaurant: Restaurant; seen: Cart }

type Queued = CartChange & { key: string }

const contents = (cart: Cart) => cart.lines.map(line => `${line.dish.id}×${line.quantity}`).join()

/**
 * What the cart will look like, from prices already on the page. The server still decides: it
 * checks diet, allergies, budget and opening hours, and its answer replaces this. An increase
 * above the budget is never shown, because the server would refuse it.
 */
export function preview(cart: Cart, change: CartChange): Cart {
  const line = (dish: Dish, quantity: number, blockers: string[] = []) =>
    ({ dish, quantity, unit_paise: dish.price * 100, subtotal_paise: dish.price * 100 * quantity, blockers })
  let { lines, restaurant } = cart
  if (change.kind === 'add') {
    const present = lines.find(item => item.dish.id === change.dish.id)
    lines = present ? lines.map(item => item === present ? line(item.dish, item.quantity + 1, item.blockers) : item)
      : [...lines, line(change.dish, 1)].sort((a, b) => a.dish.id < b.dish.id ? -1 : 1)
    restaurant = change.restaurant
  } else if (change.kind === 'set') {
    lines = lines.map(item => item.dish.id === change.id ? line(item.dish, change.quantity, item.blockers) : item)
  } else if (change.kind === 'remove') {
    lines = lines.filter(item => item.dish.id !== change.id)
  } else if (change.kind === 'clear') {
    lines = []
  } else {
    lines = [line(change.dish, 1)]
    restaurant = change.restaurant
  }
  const total_paise = lines.reduce((sum, item) => sum + item.subtotal_paise, 0)
  const cap = cart.constraints?.max_total_paise
  const grows = change.kind === 'add' || change.kind === 'switch' || total_paise > cart.total_paise
  if (grows && cap != null && total_paise > cap) return cart
  return lines.length ? { ...cart, lines, restaurant, total_paise }
    : { ...cart, lines, restaurant: null, total_paise, blockers: [], eta: null }
}

function send(token: CustomerSession, change: Queued, cart: Cart): Promise<Cart> {
  const guard = { expected_version: cart.version, idempotency_key: change.key }
  if (change.kind === 'switch') {
    // Agreeing to replace one cart never replaces a different one.
    if (contents(change.seen) !== contents(cart)) {
      return Promise.reject(new AccountError(409, 'Your cart changed, so it wasn’t replaced. Choose the dish again.', undefined, 'cart_changed'))
    }
    return account('/cart/switch', 'POST', token, {
      ...guard, cart_id: cart.cart_id, dish_id: change.dish.id, restaurant_id: change.restaurant.id,
    })
  }
  if (change.kind === 'add') return account('/cart/items', 'POST', token, { ...guard, quantity: 1, dish_id: change.dish.id })
  if (change.kind === 'set') return account(`/cart/items/${change.id}`, 'PUT', token, { ...guard, quantity: change.quantity })
  const path = change.kind === 'remove' ? `/cart/items/${change.id}` as const : '/cart' as const
  return account(`${path}?expected_version=${guard.expected_version}&idempotency_key=${guard.idempotency_key}`, 'DELETE', token)
}

/**
 * Sends cart changes one at a time and in order, each against the latest confirmed version, so
 * quick taps are neither lost nor able to overtake each other. Taps on one quantity that have not
 * been sent yet become a single request for the final number.
 */
export function useCartQueue({ token, cart, onSaved, onFailed }: {
  token: CustomerSession
  cart: Cart | undefined
  onSaved: (cart: Cart) => void
  /** `stale` means the shown cart can no longer be trusted and has to be read again. */
  onFailed: (error: unknown, stale: boolean) => void
}) {
  const [waiting, setWaiting] = useState<Queued[]>([])
  const queue = useRef<Queued[]>([])
  const sending = useRef(false)
  const latest = useRef(cart)
  latest.current = cart
  const handlers = useRef({ onSaved, onFailed })
  handlers.current = { onSaved, onFailed }

  const drain = useCallback(async () => {
    if (sending.current) return
    sending.current = true
    while (queue.current.length && latest.current) {
      const change = queue.current[0], base = latest.current
      const attempt = () => send(token, change, base)
      try {
        // The same key and version make a repeat safe: the server returns its first answer.
        const saved = await attempt().catch(error => interrupted(error) ? attempt() : Promise.reject(error))
        queue.current = queue.current.slice(1)
        // The next change must build on this answer even before React has drawn it.
        if (latest.current?.cart_id !== saved.cart_id || latest.current.version <= saved.version) latest.current = saved
        handlers.current.onSaved(saved)
      } catch (error) {
        const refused = error instanceof AccountError && error.status < 500
          && error.code !== 'cart_changed' && ![401, 404, 408, 429].includes(error.status)
        // A refused change leaves the others alone. Anything else makes them unsafe to send.
        queue.current = refused ? queue.current.slice(1) : []
        handlers.current.onFailed(error, !refused)
      }
      setWaiting(queue.current)
    }
    sending.current = false
  }, [token])

  const change = useCallback((next: CartChange) => {
    const old = queue.current, last = old.at(-1)
    // A second tap on Add before the first is saved is the same wish, not a second plate.
    if (next.kind === 'add' && old.some(item => item.kind === 'add' && item.dish.id === next.dish.id)) return
    const unsent = old.length > (sending.current ? 1 : 0)
    const replaces = unsent && last?.kind === 'set' && (next.kind === 'set' || next.kind === 'remove') && last.id === next.id
    queue.current = [...(replaces ? old.slice(0, -1) : old), { ...next, key: crypto.randomUUID() }]
    setWaiting(queue.current)
    void drain()
  }, [drain])

  const shown = useMemo(() => cart && waiting.reduce(preview, cart), [cart, waiting])
  return { shown, waiting, change }
}
