import { useState } from 'react'
import { account, formatRupees, type Match } from './api'

type Group = {
  id: string; version: number; owner: boolean; state: string; total_paise: number
  members: { alias: string; self: boolean; items: Record<string, number>; subtotal_paise: number }[]
  review?: { action: string; stage: number; quote: { cart: { total_paise: number; lines: { dish: { name: string }; quantity: number; subtotal_paise: number }[] }; destination: { city: string; source: string }; approvals_required: number } }
  receipt?: { order_id: string }
  invite?: string
}

export function GroupOrder({ token, onCommerceChange }: { token: string; onCommerceChange: () => void }) {
  const [group, setGroup] = useState<Group>()
  const [budget, setBudget] = useState('500')
  const [link, setLink] = useState(window.location.hash.startsWith('#group=') ? window.location.href : '')
  const [share, setShare] = useState('')
  const [dish, setDish] = useState('')
  const [quantity, setQuantity] = useState('1')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [suggestions, setSuggestions] = useState<Match[]>([])
  async function perform(work: () => Promise<void>) {
    setBusy(true); setError('')
    try { await work() } catch (e) { setError(e instanceof Error ? e.message : 'Request failed. Refresh before retrying.') }
    finally { setBusy(false) }
  }
  async function command(operation: string) {
    if (!group) return
    const next = await account<Group>(`/groups/${group.id}`, 'POST', token, {
      operation, expected_version: group.version, key: crypto.randomUUID(),
      ...(operation === 'item' && { dish_id: dish, quantity: Number(quantity) }),
      ...(operation === 'confirm' && { action: group.review?.action }),
    })
    setGroup(next)
    if (operation === 'preview' || operation === 'confirm') onCommerceChange()
    if (next.invite) setShare(`${window.location.origin}/#group=${next.id}:${next.invite}`)
    if (operation === 'revoke') setShare('')
  }
  return <section className="panel" aria-label="Group ordering">
    <h2>Group ordering</h2>
    <p>Everyone signs in with their own profile. Shared dishes follow the strictest diet, combined exclusions and budget limits. Listed allergens do not verify cross-contact.</p>
    <label>Group budget in rupees<input type="number" min="1" value={budget} onChange={e => setBudget(e.target.value)} /></label>
    <button disabled={busy} onClick={() => void perform(async () => {
      setGroup(await account<Group>('/groups', 'POST', token, { budget_paise: Math.round(Number(budget) * 100) }))
      setShare('')
    })}>Create group</button>
    <label>Shared invitation link<input value={link} onChange={e => setLink(e.target.value)} /></label>
    <button disabled={busy} onClick={() => void perform(async () => {
      const url = new URL(link)
      const id = url.hash.replace('#group=', '').split(':')[0]
      if (url.origin !== window.location.origin || !/^[a-f0-9-]{36}$/.test(id)) throw new Error('Invalid group link.')
      setGroup(await account<Group>(`/groups/${id}`, 'GET', token))
      setLink(''); window.history.replaceState(null, '', window.location.pathname)
    })}>Open joined group</button>
    <button disabled={busy} onClick={() => void perform(async () => {
      const url = new URL(link)
      if (url.origin !== window.location.origin) throw new Error('Use a link for this site.')
      const [id, invite] = url.hash.replace('#group=', '').split(':')
      if (!/^[a-f0-9-]{36}$/.test(id) || !invite) throw new Error('Invalid invitation link.')
      // Invite redemption is serialized by the server; it does not require a public group read.
      const version = 1
      setGroup(await account<Group>(`/groups/${id}`, 'POST', token, {
        operation: 'join', expected_version: version || 1, key: crypto.randomUUID(), token: invite,
      }))
      setLink(''); window.history.replaceState(null, '', window.location.pathname)
    })}>Join group</button>
    {share && <label>Copy this invitation once<input readOnly value={share} /></label>}
    {group && <>
      <p>{group.state} · {formatRupees(group.total_paise)}</p>
      <p>Group {group.id}</p>
      <button disabled={busy} onClick={() => void perform(async () => { setGroup(await account<Group>(`/groups/${group.id}`, 'GET', token)) })}>Refresh group</button>
      {group.members.map((m, i) => <p key={i}>{m.alias}{m.self ? ' (you)' : ''}: {Object.entries(m.items).map(([d, q]) => `${d} × ${q}`).join(', ') || 'No items'} · {formatRupees(m.subtotal_paise)}</p>)}
      {group.state === 'OPEN' && <>
        <button disabled={busy} onClick={() => void perform(async () => {
          const data = await account<{ recommendations: { match: Match }[] }>('/recommendations/now', 'GET', token)
          setSuggestions(data.recommendations.map(r => r.match))
        })}>Suggestions for this time</button>
        <p>Uses catalog hours and meal-time heuristics; no live kitchen or nutrition verification. Suggestions use your profile; group edits recheck everyone.</p>
        {suggestions.map(m => <button key={m.dish.id} onClick={() => setDish(m.dish.id)}>{m.dish.name} ({m.dish.id}) · {formatRupees(m.dish.price * 100)}</button>)}
        <label>Catalog dish ID<input value={dish} onChange={e => setDish(e.target.value)} /></label>
        <label>Your quantity (0 removes)<input type="number" min="0" max="99" value={quantity} onChange={e => setQuantity(e.target.value)} /></label>
        <button disabled={busy} onClick={() => void perform(() => command('item'))}>Update my items</button>
        {group.owner && <>
          <button disabled={busy} onClick={() => void perform(() => command('invite'))}>Create invitation</button>
          <button disabled={busy} onClick={() => void perform(() => command('revoke'))}>Revoke invitation</button>
          <p>Review imports the group into your empty cart and locks membership. Use your saved destination.</p>
          <button disabled={busy} onClick={() => void perform(() => command('preview'))}>Lock and review group</button>
        </>}
      </>}
      {group.owner && group.review && <>
        {group.review.quote.cart.lines.map((line, i) => <p key={i}>{line.dish.name} x {line.quantity}: {formatRupees(line.subtotal_paise)}</p>)}
        <p>Destination: {group.review.quote.destination.city} ({group.review.quote.destination.source})</p>
        <p>Simulated total {formatRupees(group.review.quote.cart.total_paise)} · approval {group.review.stage} of {group.review.quote.approvals_required}</p>
        <button disabled={busy} onClick={() => void perform(() => command('confirm'))}>{group.review.stage === 2 ? 'Confirm this amount again' : 'Confirm simulated group order'}</button>
      </>}
      {group.receipt && <p>Simulated order {group.receipt.order_id}. Track it from Orders.</p>}
    </>}
    {error && <p role="alert">{error}</p>}
  </section>
}
