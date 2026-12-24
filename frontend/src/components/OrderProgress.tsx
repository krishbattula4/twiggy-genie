import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Ban, Clock, PackageCheck, Sparkles, Truck, X } from 'lucide-react'
import { formatEta, type OrderReceipt } from '../api'

type Stage = 'placed' | 'accepted' | 'preparing' | 'transit' | 'delivered' | 'cancelled'

const STEP_INDEX: Record<string, number> = {
  PLACED: 0, ACCEPTED: 1, PREPARING: 2, OUT_FOR_DELIVERY: 3, DELIVERED: 4,
}

/** Fraction of a simulated stage, using only server-recorded events and the simulated estimate. */
function elapsedRatio(from: number, to: number, now: number) {
  if (!Number.isFinite(from) || !Number.isFinite(to) || to <= from) return null
  return Math.min(1, Math.max(0, (now - from) / (to - from)))
}

function computeSimulatedProgress(order: OrderReceipt, now: number): { percent: number; label: string; stage: Stage } {
  const at = (status: string) => Date.parse(order.events.find(item => item.status === status)?.occurred_at ?? '')
  if (order.status === 'CANCELLED') {
    return { percent: 0, label: 'Order cancelled · simulation stopped', stage: 'cancelled' }
  }
  if (order.status === 'DELIVERED') {
    return { percent: 100, label: 'Delivered (simulated)', stage: 'delivered' }
  }
  if (order.status === 'PLACED') {
    return { percent: 4, label: 'Waiting for kitchen acceptance (simulated)', stage: 'placed' }
  }
  if (order.status === 'ACCEPTED') {
    return { percent: 18, label: 'Kitchen accepted · starting prep (simulated)', stage: 'accepted' }
  }
  if (order.status === 'PREPARING') {
    const prepMinutes = order.cart.eta?.prep_minutes
    const ratio = prepMinutes == null
      ? null : elapsedRatio(at('PREPARING'), Date.parse(order.placed_at) + prepMinutes * 60_000, now)
    // Preparing stop (36%) up to, but never reaching, the on-the-way stop (68%).
    return { percent: Math.round(36 + (ratio ?? 0) * 28), label: 'Cooking in the kitchen (simulated)', stage: 'preparing' }
  }
  const travelMinutes = order.cart.eta?.travel_minutes
  const out = at('OUT_FOR_DELIVERY')
  const ratio = travelMinutes == null ? null : elapsedRatio(out, out + travelMinutes * 60_000, now)
  if (ratio == null) return { percent: 68, label: 'On the way · simulated progress (no ETA)', stage: 'transit' }
  return {
    percent: Math.round(68 + ratio * 26),
    label: `On the way · simulated progress (${Math.round(ratio * 100)}% of ${travelMinutes} min est.)`,
    stage: 'transit',
  }
}

function CookingPotSvg() {
  return (
    <span className="sim-kitchen-pot is-cooking" aria-hidden="true">
      <svg width="34" height="34" viewBox="0 0 36 36" fill="none" focusable="false">
        <path className="steam-wisp steam-wisp-1" d="M12.5 14C11.2 11.5 13.8 9.8 12.6 7" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        <path className="steam-wisp steam-wisp-2" d="M18 13.5C16.7 10.6 19.4 8.6 18.1 5.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        <path className="steam-wisp steam-wisp-3" d="M23.5 14C22.2 11.5 24.8 9.8 23.6 7" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
        <rect x="8.5" y="16.5" width="19" height="11.5" rx="4.5" fill="var(--surface)" stroke="currentColor" strokeWidth="2" />
        <path d="M5.5 19.5H8.5M27.5 19.5H30.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
        <path d="M12.5 16.5H23.5" stroke="var(--accent)" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M10.5 31H25.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" opacity="0.45" />
      </svg>
    </span>
  )
}

function ScooterSvg() {
  return (
    <svg width="34" height="24" viewBox="0 0 38 26" fill="none" focusable="false" aria-hidden="true">
      <circle cx="9" cy="20" r="4" fill="var(--surface)" stroke="currentColor" strokeWidth="2.1" />
      <circle cx="9" cy="20" r="1.4" fill="var(--accent)" />
      <circle cx="29" cy="20" r="4" fill="var(--surface)" stroke="currentColor" strokeWidth="2.1" />
      <circle cx="29" cy="20" r="1.4" fill="var(--accent)" />
      <path d="M13 20H21L24.5 13.5H27.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M7.5 15.5C9.5 12.2 14.2 12 17.8 14L20.5 18.5H9.5" fill="var(--accent-soft)" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
      <rect x="5" y="6.5" width="9.5" height="7" rx="2" fill="var(--accent-fill)" />
      <path d="M8 9.2H11.5" stroke="var(--accent-ink)" strokeWidth="1.6" strokeLinecap="round" />
      <path d="M23.5 9.5L26 10.5L28 16.5" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="30" cy="11.5" r="2.2" fill="var(--warn)" />
      <path className="scooter-puff" d="M2.2 19.5H4.2M1 16.8H3.4" stroke="var(--quiet)" strokeWidth="1.5" strokeLinecap="round" opacity="0.65" />
    </svg>
  )
}

/** Shared by Orders and the Genie receipt so both show the same simulator stage. */
export function OrderProgress({ order, active }: { order: OrderReceipt; active: boolean }) {
  const [now, setNow] = useState(Date.now())
  const { status } = order
  useEffect(() => {
    if (!active || (status !== 'PREPARING' && status !== 'OUT_FOR_DELIVERY')) return
    setNow(Date.now())
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [active, status, order.order_id])

  const progress = computeSimulatedProgress(order, now)
  const step = STEP_INDEX[status] ?? -1
  return (
    <div className={`sim-route-card sim-${progress.stage}`} role="group" aria-label="Simulated delivery progress">
      <div className="sim-route-head">
        <span className="sim-route-status">
          {progress.stage === 'preparing' ? <CookingPotSvg />
            : progress.stage === 'delivered' ? <PackageCheck aria-hidden size={18} className="sim-delivered-icon" />
              : progress.stage === 'transit' ? <Truck aria-hidden size={17} className="sim-transit-icon" />
                : progress.stage === 'cancelled' ? <Ban aria-hidden size={18} className="sim-cancelled-icon" />
                  : <Clock aria-hidden size={16} />}
          <span>{progress.label}</span>
        </span>
        <span className="sim-badge">Simulated · no GPS</span>
      </div>
      {progress.stage !== 'cancelled' && (
        <div className="sim-track-stage" aria-hidden="true">
          <div className="sim-track-rail">
            <div className="sim-track-fill" style={{ width: `${progress.percent}%` }} />
          </div>
          <div className="sim-track-stops">
            {[[0, 4], [2, 36], [3, 68], [4, 96]].map(([from, left]) => (
              <span key={left} className={`sim-stop ${step >= from ? 'is-lit' : ''}`} style={{ left: `${left}%` }} />
            ))}
          </div>
          <div
            className={`sim-scooter ${progress.stage === 'transit' ? 'is-moving' : ''} ${progress.stage === 'delivered' ? 'is-arrived' : ''}`}
            style={{ left: `${Math.min(96, Math.max(4, progress.percent))}%` }}
          >
            <ScooterSvg />
          </div>
          <div className="sim-track-labels">
            <span>Kitchen</span>
            <span>Preparing</span>
            <span>On the way</span>
            <span>Delivered</span>
          </div>
        </div>
      )}
      {order.cart.eta && progress.stage !== 'cancelled' && progress.stage !== 'delivered' && (
        <p className="muted-copy sim-eta-note tabular">{formatEta(order.cart.eta)}</p>
      )}
    </div>
  )
}

export type Celebration = { orderId: string; kind: 'placed' | 'delivered'; restaurant: string; at: number }

const SPARK_ANGLES = [0, 45, 90, 135, 180, 225, 270, 315]

/** Inline inside Orders. A toast over every other view, so the moment is never lost. */
export function OrderCelebration({ celebration, toast, onView, onDismiss }: {
  celebration: Celebration
  toast?: boolean
  onView?: () => void
  onDismiss?: () => void
}) {
  const delivered = celebration.kind === 'delivered'
  const banner = (
    <div className={`order-celebration celebration-${celebration.kind} ${toast ? 'celebration-toast' : ''}`} role="status" aria-live="polite">
      <span className="celebration-burst" aria-hidden="true">
        {SPARK_ANGLES.map(angle => <i key={angle} style={{ ['--spark-angle' as string]: `${angle}deg` }} />)}
      </span>
      <Sparkles aria-hidden size={18} className="celebration-icon" />
      <div>
        <strong>{delivered ? 'Simulated order delivered!' : 'Simulated order placed!'}</strong>
        <p className="muted-copy">
          {delivered
            ? `${celebration.restaurant} order reached the simulated destination.`
            : `Following simulated updates from ${celebration.restaurant}.`}
        </p>
      </div>
      {toast && <div className="celebration-actions">
        <button type="button" className="btn-soft btn-compact" onClick={onView}>View order</button>
        <button type="button" className="icon-btn icon-btn-sm" aria-label="Dismiss order update" onClick={onDismiss}><X aria-hidden size={15} /></button>
      </div>}
    </div>
  )
  return toast ? createPortal(banner, document.body) : banner
}
