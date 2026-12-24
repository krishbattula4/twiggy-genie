import { useEffect, useRef, useState } from 'react'
import { MapPin, ShieldCheck } from 'lucide-react'
import { formatEta, formatRupees, type Preview } from '../api'
import { ConfirmDialog } from './ConfirmDialog'

/** One reviewed quote. The key is reused on retry so an uncertain response cannot order twice. */
export type Checkout = { quote: Preview; key: string; challenge?: string; uncertain?: boolean }

export function CheckoutReview({ checkout, busy, onApprove, onRefresh, onDismiss }: {
  checkout: Checkout
  busy: boolean
  onApprove: () => void
  onRefresh: () => void
  onDismiss: () => void
}) {
  const { quote, challenge, uncertain } = checkout
  const [now, setNow] = useState(Date.now())
  const [secondOpen, setSecondOpen] = useState(Boolean(challenge) && !uncertain)
  const cardRef = useRef<HTMLElement>(null)
  useEffect(() => {
    cardRef.current?.scrollIntoView({ block: 'nearest' })
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [])
  // The server has recorded the first approval. Ask separately for the second.
  useEffect(() => { if (challenge) setSecondOpen(true) }, [challenge])

  const total = formatRupees(quote.cart.total_paise)
  const fees = quote.cart.additional_fees_paise ?? 0
  const seconds = Math.max(0, Math.ceil((Date.parse(quote.expires_at) - now) / 1000))
  const twoStep = quote.approvals_required > 1
  const stage = challenge ? 2 : 1
  // An uncertain attempt may already be complete. Only its original key can tell.
  const expired = seconds === 0 && !uncertain

  return (
    <article ref={cardRef} className="quote-card checkout-review" aria-label="Checkout review">
      <h3>Simulated preview · {total}</h3>
      <ul className="review-lines">
        {quote.cart.lines.map(line => (
          <li key={line.dish.id} className="tabular checkout-line">
            <span>{line.quantity} × {line.dish.name}</span><span>{formatRupees(line.subtotal_paise)}</span>
          </li>
        ))}
        <li className="tabular checkout-line"><span>Additional fees (simulated)</span><span>{formatRupees(fees)}</span></li>
      </ul>
      <p className="review-dest">
        <MapPin aria-hidden size={14} />
        <span>{quote.destination.address_text ?? 'Simulated destination'} · {quote.destination.city}</span>
      </p>
      <p className="muted-copy tabular">{formatEta(quote.cart.eta)}. Live tracking is a faster simulation of about 2 minutes.</p>
      {twoStep && (
        <div className="approval-meter" aria-hidden="true">
          {Array.from({ length: quote.approvals_required }, (_, i) => <span key={i} className={i < stage ? 'is-active' : ''} />)}
        </div>
      )}
      <p className="muted-copy tabular">
        {quote.approvals_required} approval(s) required.{' '}
        {expired ? 'This review has expired.' : `Review expires in ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}.`}
      </p>
      {uncertain && (
        <p className="inline-warn" role="alert">
          The connection dropped before a reply arrived, so this order may already be placed. Checking again is safe and never places a second order.
        </p>
      )}
      {!uncertain && !expired && (
        <p className="muted-copy">
          {challenge ? 'First approval recorded. Nothing is ordered until you confirm again.' : 'Nothing is ordered until you approve. No payment is taken.'}
        </p>
      )}
      <div className="review-actions">
        {expired ? (
          <button type="button" className="btn-primary" disabled={busy} onClick={onRefresh}>Refresh review</button>
        ) : (
          <button type="button" className="btn-primary" disabled={busy} onClick={challenge && !uncertain ? () => setSecondOpen(true) : onApprove}>
            <ShieldCheck aria-hidden size={15} />
            <span>{busy ? 'Working…' : uncertain ? 'Check this order' : challenge ? `Review second approval · ${total}`
              : twoStep ? `Approve ${total} · step 1 of 2` : `Place simulated order · ${total}`}</span>
          </button>
        )}
        {!uncertain && <button type="button" className="btn-ghost" disabled={busy} onClick={onDismiss}>Not now</button>}
      </div>
      {secondOpen && challenge && !uncertain && !expired && (
        <ConfirmDialog
          title="Confirm this amount again"
          message={`This simulated order from ${quote.cart.restaurant?.name ?? 'your restaurant'} totals ${total}, above ₹2,000. It needs a second approval before it is placed.`}
          confirmLabel={`Place simulated order · ${total}`}
          busy={busy}
          onConfirm={onApprove}
          onCancel={() => setSecondOpen(false)}
        />
      )}
    </article>
  )
}
