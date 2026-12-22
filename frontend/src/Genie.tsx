import { useEffect, useRef, useState } from 'react'
import { account, endpoint } from './api'
import type { Cart, Page, Preview } from './Shop'

type Trace = { name: string; outcome: string; ms: number }
type Record = { request_id: string; replies: string[]; intent: string; error?: string; tools: Trace[] }
type Review = { stage: number; quote: Preview; action: string }
type State = { session: string; revision: number; ai: boolean; busy: boolean; history: Record[]
  cards: Page['matches']; review?: Review; order?: string }
type Receipt = { order_id: string; status: string; cart: Cart }
type Update = Trace & { type: string; seq: number; request_id: string; label: string
  cart: Cart; text: string; message: string; receipt: Receipt }

const money = (paise: number) => '₹' + (paise / 100).toLocaleString('en-IN')

function Summary({ cart }: { cart: Cart }) {
  return <>
    <strong>{cart.restaurant?.name} · {money(cart.total_paise)}</strong>
    {cart.lines.map(line => <p key={line.dish.id}>{line.quantity} × {line.dish.name}
      {' at '}{money(line.unit_paise)} each</p>)}
    <p>Simulated ETA {cart.eta?.total_minutes} min</p>
  </>
}

export function Genie({ token, onCart, cart }: {
  token: string; onCart: (value: Cart) => void; cart?: Cart
}) {
  const [data, setData] = useState<State>()
  const [input, setInput] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [events, setEvents] = useState<string[]>([])
  const [receipt, setReceipt] = useState<Receipt>()
  const stop = useRef<AbortController | null>(null)
  const transcript = useRef<HTMLDivElement>(null)
  const load = () => account<State>('/genie', 'GET', token)
  useEffect(() => {
    let active = true
    account<State>('/genie', 'GET', token).then(value => {
      if (active) setData(value)
    }).catch(() => { if (active) setError('Conversation unavailable.') })
    return () => { active = false; stop.current?.abort() }
  }, [token])
  useEffect(() => {
    const box = transcript.current
    if (box) box.scrollTop = box.scrollHeight
  }, [data, events])

  async function recover(clear = false) {
    setBusy(true)
    setError('')
    try {
      if (clear && data) {
        await account('/genie', 'DELETE', token, { session: data.session, revision: data.revision })
        setReceipt(undefined)
      }
      setData(await load())
      onCart(await account<Cart>('/cart', 'GET', token))
      setEvents([])
    } catch { setError('Unable to sync. Refresh or sign in again.') }
    finally { setBusy(false) }
  }

  const review = data?.review
  const valid = review && review.quote.cart.cart_id === cart?.cart_id &&
    review.quote.cart.version === cart?.version && Date.parse(review.quote.expires_at) > Date.now()

  async function send(text: string) {
    if (!data || busy || !text.trim() || stop.current) return
    setInput('')
    setBusy(true)
    setError('')
    setEvents([])
    const controller = new AbortController()
    stop.current = controller
    const id = crypto.randomUUID()
    try {
      const response = await fetch(endpoint('/genie/turn'), {
        method: 'POST', cache: 'no-store', credentials: 'omit', redirect: 'error',
        headers: { Authorization: 'Bearer ' + token, 'Content-Type': 'application/json' },
        body: JSON.stringify({ session: data.session, revision: data.revision,
          request_id: id, text, action: valid ? review.action : null }),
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
          if (e.type === 'assistant_delta' || e.type === 'tool_started') {
            setEvents(old => [...old, e.text || e.label + '…'])
          }
          if (e.type === 'tool_finished' || e.type === 'tool_failed') {
            setEvents(old => [...old, e.name + ' · ' + e.outcome + ' · ' + e.ms + ' ms'])
          }
          if (e.type === 'error') setError(e.message)
          if (e.type === 'cart_updated') onCart(e.cart)
          if (e.type === 'order_status' || e.type === 'order_placed') setReceipt(e.receipt)
          if (e.type === 'turn_completed') completed = true
        }
      }
      if (!completed) throw new Error()
      setData(await load())
      setEvents([])
    } catch {
      setData(undefined)
      setError('Stream interrupted. Refresh conversation and check orders before retrying.')
    } finally {
      stop.current = null
      setBusy(false)
    }
  }

  return <section className="shop genie" aria-label="Genie chat">
    <h2>Genie · {data?.ai ? 'Gemini' : 'Local mode'}</h2>
    <p>Try “300 rupaye ke andar kuch veg suggest karo”. Keep personal details, health information
      and secrets out of chat. Filters can miss sensitive text. Set allergies in your profile.</p>
    <div className="conversation" ref={transcript} aria-live="polite">
      {data?.history.map(item => <article key={item.request_id}>
        <strong>You · {item.intent}</strong>
        <p>{item.replies.slice(1).join(' ') || item.error}</p>
        {item.tools.map((call, i) => <div key={i}>{call.name} · {call.outcome} · {call.ms} ms</div>)}
      </article>)}
      {events.map((value, i) => <div key={i}>{value}</div>)}
    </div>
    <fieldset disabled={busy || data?.busy || !data}>
      <div className="choices">
        {data?.cards.map(({ restaurant, dish, orderable, eta }, i) =>
          <article key={dish.id}>
            <strong>{i + 1}. {dish.name} · ₹{dish.price}</strong>
            <p>{restaurant.name} · ★ {restaurant.rating} · {dish.veg_type} · Spice {dish.spice_level}</p>
            <p>Listed allergens · {dish.allergens?.join(', ') || 'none listed'}</p>
            {eta.total_minutes != null && <p>Simulated ETA {eta.total_minutes} min</p>}
            <button disabled={!orderable} onClick={() => send('add option ' + (i + 1))}>
              {orderable ? 'Choose option ' + (i + 1) : 'Unavailable'}</button>
            <button onClick={() => send('menu option ' + (i + 1))}>Menu {i + 1}</button>
          </article>)}
      </div>
      {receipt && <article><h2>Simulation · {receipt.status}</h2>
        <p>{receipt.order_id}</p><Summary cart={receipt.cart} /></article>}
      {data?.order && <>
        <button onClick={() => send('track ' + data.order)}>Track order</button>
        <button onClick={() => send('cancel ' + data.order)}>Cancel order</button>
      </>}
      {review && valid && <article className="review">
        <h2>Review · approval {review.stage} of {review.quote.approvals_required}</h2>
        <Summary cart={review.quote.cart} />
        <p>{review.quote.destination.address_text ?? 'Simulated destination'} · {review.quote.destination.city}</p>
        <p>Expires {new Date(review.quote.expires_at).toLocaleString()}</p>
        <button onClick={() => send('yes')}>
          {review.stage === 2 ? 'Confirm again' : 'Confirm simulation'} · {money(review.quote.cart.total_paise)}
        </button>
        <button onClick={() => send('no')}>Dismiss</button>
      </article>}
      {review && cart && !valid && <p>Request a fresh review before confirming.</p>}
      <form onSubmit={e => { e.preventDefault(); void send(input) }}>
        <input value={input} onChange={e => setInput(e.target.value)} aria-label="Message Genie"
          placeholder="Ask Genie…" maxLength={350} autoComplete="off" required />
        <button>Send</button>
        {!!cart?.lines.length && <button type="button" onClick={() => send('preview')}>Review with Genie</button>}
      </form>
    </fieldset>
    {error && <p role="alert">{error}</p>}
    {busy && <button onClick={() => stop.current?.abort()}>Stop</button>}
    {data?.busy && <p>Turn in progress. Refresh shortly.</p>}
    {!busy && <>
      <button onClick={() => recover()}>Refresh conversation</button>
      {!!data?.history.length && <button onClick={() => {
        if (window.confirm('Delete this chat and its pending review? Your cart stays.')) void recover(true)
      }}>Delete chat</button>}
    </>}
  </section>
}
