import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, ShieldAlert, Sparkles, Trash2 } from 'lucide-react'
import {
  account,
  type CustomerSession,
  type Cart,
  type Dish,
  type OrderReceipt,
  type Page,
  type Profile,
  type Restaurant,
} from '../api'

type Suggestion = {
  dishId: string
  dishName: string
  restaurantId: string
  restaurantName: string
  count: number
  lastOrderedAt: string
  status: 'eligible' | 'blocked'
  reason: string
  price?: number
  liveDish?: Dish
  liveRestaurant?: Restaurant
}

/** Consent for this signed-in page only. Clearing it hides every order placed before `since`. */
export type PastOrderMemory = { since: string | null }

const MEMORY_KEY = 'memory-opt-in'

export function clearStoredMemoryPreference() {
  try {
    localStorage.removeItem(MEMORY_KEY)
  } catch {
    // Ignore restricted storage.
  }
}

export function PreferenceMemory({
  token,
  hidden = false,
  profile,
  orders,
  cart,
  memory,
  onMemoryChange,
  onAddDish,
  headerControls,
}: {
  token: CustomerSession
  hidden?: boolean
  profile: Profile
  orders: OrderReceipt[]
  cart?: Cart
  memory?: PastOrderMemory
  onMemoryChange: (memory?: PastOrderMemory) => void
  onAddDish: (dish: Dish, restaurant: Restaurant) => void
  headerControls?: ReactNode
}) {
  const enabled = Boolean(memory)
  const clearedAt = memory?.since ?? null
  const [suggestions, setSuggestions] = useState<Suggestion[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const persist = useCallback((nextEnabled: boolean, nextCleared: string | null) => {
    generation.current += 1
    onMemoryChange(nextEnabled ? { since: nextCleared } : undefined)
    setLoading(false)
    clearStoredMemoryPreference()
  }, [onMemoryChange])

  useEffect(() => { clearStoredMemoryPreference() }, [])

  const generation = useRef(0)

  const revalidate = useCallback(async () => {
    const requestGeneration = ++generation.current
    if (!enabled) {
      setSuggestions([])
      return
    }
    setLoading(true)
    setSuggestions([])
    setError('')
    try {
      const relevant = orders.filter(order => {
        if (order.status !== 'DELIVERED') return false
        if (!clearedAt) return true
        return Date.parse(order.placed_at) > Date.parse(clearedAt)
      })
      const aggregated = new Map<string, {
        dishId: string
        dishName: string
        restaurantId: string
        restaurantName: string
        count: number
        lastOrderedAt: string
      }>()
      for (const order of relevant) {
        const rest = order.cart.restaurant
        if (!rest) continue
        for (const line of order.cart.lines) {
          const existing = aggregated.get(line.dish.id)
          if (existing) {
            existing.count += 1
            if (Date.parse(order.placed_at) > Date.parse(existing.lastOrderedAt)) {
              existing.lastOrderedAt = order.placed_at
            }
          } else {
            aggregated.set(line.dish.id, {
              dishId: line.dish.id,
              dishName: line.dish.name,
              restaurantId: rest.id,
              restaurantName: rest.name,
              count: 1,
              lastOrderedAt: order.placed_at,
            })
          }
        }
      }

      const top = [...aggregated.values()]
        .sort((a, b) => b.count - a.count || Date.parse(b.lastOrderedAt) - Date.parse(a.lastOrderedAt))
        .slice(0, 5)

      if (!top.length) {
        setSuggestions([])
        return
      }

      const restIds = [...new Set(top.map(item => item.restaurantId))]
      // Menu discovery applies the current profile. Include stricter cart requests too.
      const rules = cart?.constraints
      const filters = new URLSearchParams({ limit: '50' })
      if (rules?.diet) filters.set('diet', rules.diet)
      for (const term of rules?.allergens ?? []) filters.append('allergens', term)
      if (rules?.max_eta_minutes != null) filters.set('max_eta_minutes', String(rules.max_eta_minutes))
      const menuMap = new Map<string, Page>()
      await Promise.all(
        restIds.map(async rid => {
          try {
            const needed = new Set(top.filter(item => item.restaurantId === rid).map(item => item.dishId))
            let offset = 0
            let combined: Page | undefined
            for (let pageIndex = 0; pageIndex < 5; pageIndex++) {
              const data = await account<Page>(
                `/restaurants/${encodeURIComponent(rid)}/menu?${filters}${offset ? `&offset=${offset}` : ''}`,
                'GET',
                token,
              )
              if (!combined) combined = { ...data, matches: [...data.matches] }
              else combined.matches.push(...data.matches)
              const foundAll = [...needed].every(id => combined!.matches.some(m => m.dish.id === id))
              if (foundAll || data.next_offset == null) break
              offset = data.next_offset
            }
            if (combined) menuMap.set(rid, combined)
          } catch {
            // Handled below as unavailable.
          }
        }),
      )

      const knownAllergens = new Set(profile.known_allergens ?? [])
      const checked: Suggestion[] = top.map(item => {
        if (profile.unknown_allergens.length > 0 || rules?.unresolved?.length) {
          return { ...item, status: 'blocked', reason: 'Clarify your allergy in Account first. Our menus can’t confirm it.' }
        }
        const menu = menuMap.get(item.restaurantId)
        const match = menu?.matches.find(m => m.dish.id === item.dishId)
        const rest = menu?.restaurant
        if (!menu || !match || !rest) {
          return { ...item, status: 'blocked', reason: 'Dish currently unavailable under current profile filters.' }
        }
        if (rest.city && rest.city !== profile.city) {
          return { ...item, status: 'blocked', reason: `Outside your current city (${profile.city}).`, price: match.dish.price }
        }
        if (rest.is_open === false) {
          return { ...item, status: 'blocked', reason: 'Restaurant is currently closed.', price: match.dish.price }
        }
        if (match.dish.allergens === null) {
          return { ...item, status: 'blocked', reason: 'Allergen metadata is incomplete.', price: match.dish.price }
        }
        if (match.dish.allergens.some(a => knownAllergens.has(a))) {
          return { ...item, status: 'blocked', reason: 'Conflicts with your excluded allergens.', price: match.dish.price }
        }
        if (profile.budget != null && match.dish.price > profile.budget) {
          return { ...item, status: 'blocked', reason: `Above saved budget (₹${profile.budget}).`, price: match.dish.price }
        }
        const switching = Boolean(cart?.restaurant && cart.restaurant.id !== rest.id)
        const cap = cart?.constraints ? cart.constraints.max_total_paise : (profile.budget == null ? null : profile.budget * 100)
        if (cap != null && (switching ? 0 : cart?.total_paise ?? 0) + match.dish.price * 100 > cap) {
          return { ...item, status: 'blocked', reason: 'Would exceed the effective cart budget.', price: match.dish.price }
        }
        if (!match.orderable) {
          return { ...item, status: 'blocked', reason: 'Currently not orderable with active constraints.', price: match.dish.price }
        }
        return {
          ...item,
          status: 'eligible',
          reason: switching ? 'Adding this dish requires a cart switch.' : 'Revalidated against diet, allergens, availability and budget.',
          price: match.dish.price,
          liveDish: match.dish,
          liveRestaurant: rest,
        }
      })
      if (generation.current === requestGeneration) setSuggestions(checked)
    } catch {
      if (generation.current === requestGeneration) setError('Could not revalidate past-order suggestions.')
    } finally {
      if (generation.current === requestGeneration) setLoading(false)
    }
  }, [enabled, orders, clearedAt, token, profile, cart])

  useEffect(() => {
    void revalidate()
    return () => { generation.current += 1 }
  }, [revalidate])

  return (
    <section hidden={hidden} id="memory-section" className={`view-surface view-narrow ${hidden ? "is-hidden" : ""}`} aria-label="Preference memory">
      <div className="view-header">
        <div>
          <h1 className="view-title">Preference memory</h1>
          <p className="muted-copy">
            Opt-in suggestions here and past orders in Genie, from delivered simulated orders. Personal details stay within Twiggy Genie.
          </p>
          {cart?.restaurant && <p className="muted-copy">Current cart · {cart.restaurant.name}</p>}
        </div>
        <div className="memory-controls">
          {headerControls}
          {!enabled ? (
            <button type="button" className="btn-primary btn-compact" onClick={() => persist(true, clearedAt)}>
              Enable suggestions
            </button>
          ) : (
            <>
              <button
                type="button"
                className="btn-soft btn-compact"
                onClick={() => {
                  persist(true, new Date().toISOString())
                  setSuggestions([])
                }}
              >
                <Trash2 aria-hidden size={14} />
                <span>Clear</span>
              </button>
              <button
                type="button"
                className="btn-soft btn-compact"
                onClick={() => {
                  persist(false, null)
                  setSuggestions([])
                }}
              >
                Disable
              </button>
            </>
          )}
        </div>
      </div>

      {!enabled && (
        <div className="empty-state empty-hero memory-hero">
          <span className="empty-icon empty-icon-accent" aria-hidden="true">
            <Sparkles size={24} />
          </span>
          <h3>Private reorder suggestions</h3>
          <p className="muted-copy">
            Memory suggestions are off. Enable to compute revalidated reorder ideas from your owned order history. No personal data is sent to external AI providers.
          </p>
        </div>
      )}

      {enabled && error && (
        <p className="inline-alert" role="alert">
          <AlertTriangle aria-hidden size={15} />
          <span>{error}</span>
        </p>
      )}

      {enabled && loading && <p className="muted-copy">Revalidating past dishes against live constraints…</p>}

      {enabled && !loading && !suggestions.length && (
        <div className="empty-state empty-hero">
          <span className="empty-icon" aria-hidden="true">
            <Sparkles size={24} />
          </span>
          <h3>No eligible past-order records yet</h3>
          <p className="muted-copy">Complete a simulated order to generate suggestions revalidated against your diet, allergens and budget.</p>
        </div>
      )}

      {enabled && !loading && suggestions.length > 0 && (
        <ul className="memory-list">
          {suggestions.map(item => (
            <li key={item.dishId} className={`memory-card ${item.status === 'eligible' ? 'is-ok' : 'is-blocked'}`}>
              <div className="memory-info">
                <div className="memory-title-row">
                  <strong>{item.dishName}</strong>
                  {item.price != null && <span className="tabular">₹{item.price.toLocaleString('en-IN')}</span>}
                </div>
                <p className="muted-copy">
                  {item.restaurantName} · Ordered {item.count}×
                </p>
                <p className="memory-check">
                  {item.status === 'eligible' ? (
                    <CheckCircle2 aria-hidden size={14} />
                  ) : (
                    <ShieldAlert aria-hidden size={14} />
                  )}
                  <span>{item.reason}</span>
                </p>
              </div>
              {item.status === 'eligible' && item.liveDish && item.liveRestaurant && (
                <button
                  type="button"
                  className="btn-soft"
                  disabled={!cart}
                  onClick={() => onAddDish(item.liveDish!, item.liveRestaurant!)}
                >
                  Add {item.dishName}
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
