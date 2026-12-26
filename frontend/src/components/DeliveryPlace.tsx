import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { createPortal } from 'react-dom'
import { Check, LocateFixed, MapPin, Trash2, X } from 'lucide-react'
import { account, AccountError, type Address, type CustomerSession } from '../api'

/** The simulated address is the middle of the city's restaurants, never where the customer is.
 * The word comes first, so a narrow button that cuts the label still shows it. */
export const placeName = (place: { source?: string; address_text?: string | null; city?: string }) =>
  place.address_text ?? `Simulated address${place.city ? ` · ${place.city}` : ''}`

/** Everyone gets a working address: the one they used last in this city, or the simulated one. */
export async function ensurePlace(token: CustomerSession, city: string, known?: Address[]): Promise<Address[]> {
  const list = known ?? await account<Address[]>('/addresses', 'GET', token)
  const here = list.filter(place => place.city === city)
  if (here.some(place => place.is_default)) return list
  const own = here.filter(place => place.source === 'user' && place.deliverable !== false).at(-1)
  const next = own
    ? await account<Address>(`/addresses/${encodeURIComponent(own.id)}/default`, 'PUT', token)
    : await account<Address>('/addresses/simulated', 'POST', token)
  return [...list.filter(place => place.id !== next.id).map(place => ({ ...place, is_default: false })), next]
}

type Spot = { lat: number; lng: number; accuracy?: number }

function failure(error: unknown, city: string) {
  if (error instanceof AccountError) {
    if (error.code === 'outside_delivery_area') return `Restaurants in ${city} don’t deliver to that spot, so it wasn’t saved. Try another one, or use the simulated address.`
    if (error.status === 401) return 'Your session ended. Sign in again to change your address.'
    if (error.status === 429) return 'Too many changes at once. Wait a moment, then try again.'
  }
  return 'We couldn’t save that change. Check your connection, then try again.'
}

/** The one place to choose, add or remove a delivery address. It opens from the chat, cart, catalog, group and account. */
export function DeliverySheet({ token, city, places, onChanged, onClose }: {
  token: CustomerSession
  city: string
  places: Address[]
  onChanged: () => void
  onClose: () => void
}) {
  const ref = useRef<HTMLDialogElement>(null)
  const title = useId()
  const request = useRef(0)
  const [busy, setBusy] = useState(false)
  const [locating, setLocating] = useState(false)
  const [note, setNote] = useState<{ text: string; bad?: boolean }>()
  const [spot, setSpot] = useState<Spot>()
  const [manual, setManual] = useState({ lat: '', lng: '' })
  const here = places.filter(place => place.city === city)
  const own = here.filter(place => place.source === 'user')
  const sample = here.find(place => place.source !== 'user')

  useEffect(() => {
    const dialog = ref.current!
    const trigger = document.activeElement as HTMLElement | null
    dialog.showModal()
    dialog.querySelector<HTMLElement>('h2')?.focus()
    return () => { request.current++; dialog.close(); trigger?.focus() }
  }, [])

  async function change(work: () => Promise<unknown>, done = true) {
    if (busy) return
    setBusy(true); setNote(undefined)
    try {
      await work()
      onChanged()
      if (done) onClose()
    } catch (error) { setNote({ text: failure(error, city), bad: true }) }
    finally { setBusy(false) }
  }

  /** Whether restaurants deliver here is settled now, never at checkout. */
  async function check(next: Spot) {
    const generation = ++request.current
    setSpot(undefined); setNote({ text: 'Checking whether we deliver there…' })
    try {
      const answer = await account<{ deliverable: boolean; city: string | null }>('/addresses/check', 'POST', token,
        { city, lat: next.lat, lng: next.lng })
      if (request.current !== generation) return
      if (!answer.deliverable) {
        setNote({ bad: true, text: answer.city
          ? `That spot is in ${answer.city}, and your profile city is ${city}. Change your city in Account to order there, or use the simulated address.`
          : `Restaurants in ${city} don’t deliver to that spot. Use the simulated address, or change your city in Account.` })
        return
      }
      setSpot(next)
      const metres = next.accuracy ?? 0
      setNote({ text: `Good news: we deliver there.${metres > 1000 ? ` Your device placed you within about ${Math.round(metres / 1000)} km, so the time may be a little off.` : ''}` })
    } catch { if (request.current === generation) setNote({ text: 'We couldn’t check that spot. Try again in a moment.', bad: true }) }
  }

  function locate() {
    if (!navigator.geolocation) { setNote({ text: 'This browser can’t share a location. Use the simulated address instead.', bad: true }); return }
    const generation = ++request.current
    setLocating(true); setSpot(undefined)
    setNote({ text: 'Your browser may ask for permission…' })
    navigator.geolocation.getCurrentPosition(position => {
      if (request.current !== generation) return
      setLocating(false)
      void check({ lat: position.coords.latitude, lng: position.coords.longitude, accuracy: position.coords.accuracy })
    }, error => {
      if (request.current !== generation) return
      setLocating(false)
      setNote({ bad: true, text: error?.code === 1
        ? 'Location access is blocked. Allow it in your browser’s site settings and try again, or use the simulated address.'
        : 'We couldn’t find your location. Try again, or use the simulated address.' })
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 })
  }

  function checkManual() {
    const lat = Number(manual.lat), lng = Number(manual.lng)
    if (!manual.lat.trim() || !manual.lng.trim() || !Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      setNote({ text: 'Enter a latitude between −90 and 90 and a longitude between −180 and 180.', bad: true })
      return
    }
    void check({ lat, lng })
  }

  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = String(new FormData(event.currentTarget).get('address')).trim()
    if (!spot || !name) return
    void change(() => account('/addresses', 'POST', token, { city, address_text: name, lat: spot.lat, lng: spot.lng, make_default: true }))
  }

  const choice = (selected: boolean, name: string, detail: string, choose: () => void, disabled = false) => (
    <button type="button" className="place-choice" aria-pressed={selected} disabled={busy || disabled} onClick={selected ? onClose : choose}>
      <MapPin aria-hidden size={16} />
      <span><strong>{name}</strong><small>{detail}</small></span>
      {selected && <Check aria-hidden size={17} />}
    </button>
  )

  return createPortal(
    <dialog ref={ref} className="ai-sheet place-sheet" aria-labelledby={title}
      onCancel={event => { event.preventDefault(); onClose() }}
      onClick={event => { if (event.target === event.currentTarget) onClose() }}>
      <div className="ai-sheet-panel">
        <header>
          <h2 id={title} tabIndex={-1}>Where should we deliver?</h2>
          <button type="button" className="icon-btn" aria-label="Close delivery address" onClick={onClose}><X aria-hidden size={18} /></button>
        </header>
        <div className="ai-sheet-body">
          <p className="muted-copy">Orders here are simulated. We use your address only to estimate the delivery time in {city}.</p>
          <ul className="place-list" aria-label="Your addresses">
            {own.map(place => (
              <li key={place.id}>
                {place.deliverable === false
                  ? choice(false, placeName(place), 'Outside our delivery area. Remove it or save a new spot.', () => undefined, true)
                  : choice(place.is_default, placeName(place), place.is_default ? 'Delivering here' : 'Saved address',
                    () => void change(() => account(`/addresses/${encodeURIComponent(place.id)}/default`, 'PUT', token)))}
                <button type="button" className="icon-btn" disabled={busy} aria-label={`Remove ${placeName(place)}`}
                  onClick={() => void change(() => account(`/addresses/${encodeURIComponent(place.id)}`, 'DELETE', token), false)}>
                  <Trash2 aria-hidden size={16} />
                </button>
              </li>
            ))}
            <li>{choice(Boolean(sample?.is_default), placeName({ city }), `${sample?.is_default ? 'Selected. ' : ''}A made-up spot in the city centre, not your real address.`,
              () => void change(() => account('/addresses/simulated', 'POST', token)))}</li>
          </ul>

          <section className="place-add" aria-label="Add an address">
            <button type="button" className="btn-soft" disabled={busy || locating} onClick={locate}>
              <LocateFixed aria-hidden size={16} /><span>{locating ? 'Finding you…' : 'Use my current location'}</span>
            </button>
            {note && <p className={note.bad ? 'inline-warn' : 'place-note'} role={note.bad ? 'alert' : 'status'}>{note.text}</p>}
            {spot && <form className="place-save" onSubmit={save}>
              <label>Name this address<input name="address" defaultValue="Home" autoComplete="off" required maxLength={300} /></label>
              <button type="submit" className="btn-primary" disabled={busy}>{busy ? 'Saving…' : 'Save and deliver here'}</button>
            </form>}
            <details>
              <summary>Enter map coordinates instead</summary>
              <div className="coord-grid">
                <label>Latitude<input name="lat" inputMode="decimal" value={manual.lat} onChange={event => { request.current++; setSpot(undefined); setManual(old => ({ ...old, lat: event.target.value })) }} /></label>
                <label>Longitude<input name="lng" inputMode="decimal" value={manual.lng} onChange={event => { request.current++; setSpot(undefined); setManual(old => ({ ...old, lng: event.target.value })) }} /></label>
              </div>
              <button type="button" className="btn-soft" disabled={busy} onClick={checkManual}>Check this spot</button>
            </details>
          </section>
        </div>
      </div>
    </dialog>, document.body,
  )
}
