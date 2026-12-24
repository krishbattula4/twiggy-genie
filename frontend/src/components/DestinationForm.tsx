import { useEffect, useRef, useState, type FormEvent } from 'react'

export type DestinationPin = { address_text: string; lat: number; lng: number }

export function DestinationForm({ city, onSave, onSimulate, onCancel }: {
  city: string
  onSave: (pin: DestinationPin) => void
  onSimulate?: () => void
  onCancel?: () => void
}) {
  const [pin, setPin] = useState({ lat: '', lng: '' })
  const [locating, setLocating] = useState(false)
  const [note, setNote] = useState('')
  const request = useRef(0)
  useEffect(() => () => { request.current++ }, [])

  function invalidateLocation() { request.current++; setLocating(false) }
  function locate() {
    if (!navigator.geolocation) { setNote('Location unavailable. Enter coordinates manually or choose a city simulation.'); return }
    const generation = ++request.current
    setLocating(true)
    setNote('Requesting your permission to use location…')
    navigator.geolocation.getCurrentPosition(position => {
      if (request.current !== generation) return
      setPin({ lat: String(position.coords.latitude), lng: String(position.coords.longitude) })
      setNote('Location ready. Review the pin and save it to use it for this simulation.')
      setLocating(false)
    }, () => {
      if (request.current !== generation) return
      setNote('Location unavailable or permission denied. Enter coordinates manually or choose a city simulation.')
      setLocating(false)
    }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 })
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const lat = Number(pin.lat), lng = Number(pin.lng)
    if (!pin.lat.trim() || !pin.lng.trim() || !Number.isFinite(lat) || !Number.isFinite(lng) || Math.abs(lat) > 90 || Math.abs(lng) > 180) {
      setNote('Enter valid latitude and longitude for your destination.')
      return
    }
    invalidateLocation()
    onSave({ address_text: String(data.get('address')), lat, lng })
  }
  return <form className="destination-form" onSubmit={submit}>
    <p className="muted-copy">Choose a simulated city destination or save your own pin in {city}. All estimates are simulations within catalog coverage.</p>
    {onSimulate && <button type="button" className="btn-soft" onClick={() => { invalidateLocation(); onSimulate() }}>Use simulated {city} destination</button>}
    <button type="button" className="btn-soft" disabled={locating} onClick={locate}>{locating ? 'Requesting location…' : 'Use my location'}</button>
    {note && <p className="muted-copy" role="status">{note}</p>}
    <label>Destination label<input name="address" placeholder="e.g. Home, Desk, Studio" required maxLength={300} /></label>
    <div className="coord-grid">
      <label>Latitude<input name="lat" type="number" min={-90} max={90} step="any" value={pin.lat} onChange={event => { invalidateLocation(); setPin(current => ({ ...current, lat: event.target.value })) }} required /></label>
      <label>Longitude<input name="lng" type="number" min={-180} max={180} step="any" value={pin.lng} onChange={event => { invalidateLocation(); setPin(current => ({ ...current, lng: event.target.value })) }} required /></label>
    </div>
    <div className="confirm-actions">
      <button type="submit" className="btn-soft">Save destination</button>
      {onCancel && <button type="button" className="btn-ghost" onClick={onCancel}>Cancel</button>}
    </div>
  </form>
}
