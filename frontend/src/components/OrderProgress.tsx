import { useEffect, useState } from 'react'
import { createPortal } from 'react-dom'
import { Ban, X } from 'lucide-react'
import { serverNow, type OrderReceipt } from '../api'

/** What progress needs. A group member sees this much of the host's order and nothing more. */
export type TrackedOrder = Pick<OrderReceipt, 'status' | 'placed_at' | 'simulation'> & { cart: Pick<OrderReceipt['cart'], 'eta'> }

type Stage = 'placed' | 'accepted' | 'preparing' | 'transit' | 'delivered' | 'cancelled'

const STEP_INDEX: Record<string, number> = {
  PLACED: 0, ACCEPTED: 1, PREPARING: 2, OUT_FOR_DELIVERY: 3, DELIVERED: 4,
}

/** Fraction of a simulated stage between two server deadlines. */
function elapsedRatio(from: number, to: number, now: number) {
  if (!Number.isFinite(from) || !Number.isFinite(to) || to <= from) return null
  return Math.min(1, Math.max(0, (now - from) / (to - from)))
}

function dueAt(order: TrackedOrder, status: string) {
  return Date.parse(status === 'PLACED' ? order.placed_at : order.simulation?.due[status] ?? '')
}

/** Position between two stops. It approaches the next stop, but only a server event reaches it. */
function computeSimulatedProgress(order: TrackedOrder, now: number): { percent: number; travel: number; label: string; stage: Stage } {
  const between = (from: string, to: string) => elapsedRatio(dueAt(order, from), dueAt(order, to), now) ?? 0
  switch (order.status) {
    case 'CANCELLED':
      return { percent: 0, travel: 0, label: 'Order cancelled · simulation stopped', stage: 'cancelled' }
    case 'DELIVERED':
      return { percent: 100, travel: 1, label: 'Delivered (simulated)', stage: 'delivered' }
    case 'PLACED':
      return { percent: 4 + between('PLACED', 'ACCEPTED') * 12, travel: 0, label: 'Waiting for kitchen acceptance (simulated)', stage: 'placed' }
    case 'ACCEPTED':
      return { percent: 18 + between('ACCEPTED', 'PREPARING') * 14, travel: 0, label: 'Kitchen accepted · starting prep (simulated)', stage: 'accepted' }
    case 'PREPARING':
      return { percent: 36 + between('PREPARING', 'OUT_FOR_DELIVERY') * 28, travel: 0, label: 'Cooking in the kitchen (simulated)', stage: 'preparing' }
    default: {
      const travel = between('OUT_FOR_DELIVERY', 'DELIVERED')
      return { percent: 68 + travel * 26, travel, label: 'On the way · simulated progress', stage: 'transit' }
    }
  }
}

/** Countdown to the simulator's own delivery deadline, on the server's clock. */
function simulatedTimeLeft(order: TrackedOrder, now: number) {
  const left = Math.ceil((dueAt(order, 'DELIVERED') - now) / 1000)
  if (!Number.isFinite(left) || order.status === 'DELIVERED' || order.status === 'CANCELLED') return null
  if (left <= 0) return 'Arriving now'
  return left >= 600 ? `${Math.ceil(left / 60)} min` : `${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`
}

/** The distance-based estimate a real order would have. The simulator never changes it. */
function realWorldEstimate(order: TrackedOrder) {
  const eta = order.cart.eta
  if (eta?.total_minutes == null || eta.travel_minutes == null) return null
  const seconds = (dueAt(order, 'DELIVERED') - dueAt(order, 'PLACED')) / 1000
  return {
    text: `${eta.total_minutes} min`,
    detail: `${eta.prep_minutes} min cooking + ${eta.travel_minutes} min travel`,
    spedUp: seconds < eta.total_minutes * 60 ? `This simulation takes about ${Math.max(1, Math.round(seconds / 60))} min.` : null,
  }
}

function KitchenScene() {
  return (
    <span className="sim-kitchen-pot is-cooking">
      <svg viewBox="0 -34 160 166" fill="none" focusable="false">
        <g className="steam" strokeLinecap="round">
          <path className="steam-wisp steam-wisp-1" d="M50 56C38 42 62 26 48 2" />
          <path className="steam-wisp steam-wisp-2" d="M80 54C66 36 94 16 80 -14" />
          <path className="steam-wisp steam-wisp-3" d="M110 56C98 42 122 26 112 2" />
          <path className="steam-wisp steam-wisp-4" d="M65 56C57 44 73 34 65 14" />
          <path className="steam-wisp steam-wisp-5" d="M95 56C87 44 103 34 95 14" />
        </g>
        <g className="pot-lid">
          <path d="M42 68C42 60 118 60 118 68Z" fill="var(--accent-fill)" />
          <circle cx="80" cy="58.5" r="4.5" fill="var(--accent-fill)" />
        </g>
        <path d="M40 72H120V96C120 106 112 112 102 112H58C48 112 40 106 40 96Z" fill="var(--pot)" />
        <path d="M50 80V96C50 101 53 104 58 104" stroke="#fff" strokeOpacity=".35" strokeWidth="4" strokeLinecap="round" />
        <path d="M40 80H28M120 80H132" stroke="var(--pot)" strokeWidth="7" strokeLinecap="round" />
        <path d="M36 70H124" stroke="var(--pot)" strokeWidth="6" strokeLinecap="round" />
        <g className="pot-flames">
          <path d="M58 128C52 121 61 119 59 113C67 117 68 124 64 128Z" fill="var(--flame)" />
          <path d="M77 129C70 121 81 118 79 111C89 116 90 124 84 129Z" fill="var(--flame-core)" />
          <path d="M98 128C92 121 101 119 99 113C107 117 108 124 104 128Z" fill="var(--flame)" />
        </g>
        <path d="M18 130H142" stroke="var(--edge-strong)" strokeWidth="3" strokeLinecap="round" />
      </svg>
    </span>
  )
}

function BikeSvg() {
  return (
    <svg viewBox="0 0 120 88" fill="none" focusable="false">
      <g className="scooter-puff" fill="var(--quiet)">
        <circle cx="9" cy="70" r="5" opacity=".5" /><circle cx="2" cy="64" r="3.5" opacity=".32" />
      </g>
      <rect x="16" y="26" width="32" height="27" rx="5" fill="var(--accent-fill)" />
      <path d="M16 36H48" stroke="var(--accent-ink)" strokeOpacity=".55" strokeWidth="3" />
      <path d="M24 60H66C70 60 74 57 76 52L82 34" stroke="var(--bike)" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M22 58H54L50 70H26Z" fill="var(--bike)" />
      <path d="M82 34L98 68" stroke="var(--bike)" strokeWidth="6" strokeLinecap="round" />
      <path d="M76 32H90" stroke="var(--ink)" strokeWidth="4.5" strokeLinecap="round" />
      <circle cx="92" cy="42" r="4.5" fill="var(--flame-core)" />
      {/* Rider */}
      <path d="M56 54L60 34" stroke="var(--success)" strokeWidth="13" strokeLinecap="round" />
      <path d="M61 34L79 34" stroke="var(--success)" strokeWidth="6" strokeLinecap="round" />
      <path d="M57 55L70 57L68 68" stroke="var(--ink)" strokeWidth="7" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="63" cy="17" r="9.5" fill="var(--mascot-light)" />
      <path d="M52.5 17C52.5 3 74 3 74 15L75.5 17.5Z" fill="var(--accent-fill)" />
      {[28, 98].map(x => (
        <g key={x} className="bike-wheel">
          <circle cx={x} cy="73" r="11.5" fill="var(--surface)" stroke="var(--ink)" strokeWidth="5" />
          <path d={`M${x} 65V81M${x - 8} 73H${x + 8}`} stroke="var(--quiet)" strokeWidth="2" />
        </g>
      ))}
    </svg>
  )
}

function HouseSvg({ delivered = false }: { delivered?: boolean }) {
  return (
    <svg viewBox="0 0 84 84" fill="none" focusable="false">
      <path d="M8 40L42 11L76 40" stroke="var(--accent-fill)" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M17 38V78H67V38L42 17Z" fill="var(--house)" />
      <rect x="34" y="50" width="17" height="28" rx="2" fill="var(--bike)" />
      <circle cx="42" cy="37" r="5.5" fill="var(--flame-core)" />
      {delivered && <g className="doorstep-parcel"><rect x="52" y="60" width="24" height="18" rx="3" fill="var(--accent-fill)" /><path d="M64 60V78" stroke="var(--accent-ink)" strokeOpacity=".7" strokeWidth="3" /></g>}
    </svg>
  )
}

function SuccessMark() {
  return (
    <span className="success-mark" aria-hidden="true">
      <svg viewBox="0 0 52 52" fill="none" focusable="false">
        <circle cx="26" cy="26" r="24" fill="currentColor" />
        <path className="success-tick" d="M15 27L23 35L38 18" pathLength="1" stroke="var(--surface)" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    </span>
  )
}

/** Decorative. Each stage has its own picture and only the travelling stage shows the bike. */
function StageScene({ stage, travel }: { stage: Stage; travel: number }) {
  return (
    <div className={`sim-scene scene-${stage}`} aria-hidden="true">
      {(stage === 'placed' || stage === 'accepted') && (
        <span className="scene-ticket">
          <svg viewBox="0 0 84 92" fill="none" focusable="false">
            <path d="M12 6H72V84L62 77L52 84L42 77L32 84L22 77L12 84Z" fill="var(--house)" stroke="var(--edge-strong)" strokeWidth="2" strokeLinejoin="round" />
            <path d="M24 24H60M24 36H60M24 48H44" stroke="var(--quiet)" strokeWidth="4.5" strokeLinecap="round" />
            <circle cx="60" cy="60" r="14" fill={stage === 'accepted' ? 'var(--success)' : 'var(--accent-fill)'} />
            <path d={stage === 'accepted' ? 'M53 60L58 65L67 55' : 'M60 52V60L66 63'} stroke="var(--surface)" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </span>
      )}
      {stage === 'preparing' && <KitchenScene />}
      {stage === 'transit' && (
        <>
          <span className="scene-skyline" />
          <span className="scene-road" />
          <span className="scene-house"><HouseSvg /></span>
          <span className="sim-scooter is-moving" style={{ ['--travel' as string]: travel }}>
            <span className="bike-body"><BikeSvg /></span>
          </span>
        </>
      )}
      {stage === 'delivered' && (
        <>
          <span className="scene-road is-still" />
          <span className="scene-house is-arrived"><HouseSvg delivered /></span>
          <SuccessMark />
        </>
      )}
    </div>
  )
}

/** Shared by Orders and the Genie receipt so both show the same simulator stage. */
export function OrderProgress({ order, active }: { order: TrackedOrder; active: boolean }) {
  const [now, setNow] = useState(serverNow)
  const { status } = order
  useEffect(() => {
    if (!active || status === 'DELIVERED' || status === 'CANCELLED') return
    setNow(serverNow())
    const timer = window.setInterval(() => setNow(serverNow()), 1000)
    return () => window.clearInterval(timer)
  }, [active, order, status])

  const progress = computeSimulatedProgress(order, now)
  const step = STEP_INDEX[status] ?? -1
  const remaining = simulatedTimeLeft(order, now)
  const estimate = realWorldEstimate(order)
  return (
    <div className={`sim-route-card sim-${progress.stage}`} role="group" aria-label="Simulated delivery progress">
      <div className="sim-route-head">
        <div className="sim-route-status">
          <strong>{progress.stage === 'cancelled' && <Ban aria-hidden size={18} className="sim-cancelled-icon" />}{progress.label}</strong>
          <span className="sim-badge">Simulated · no GPS</span>
        </div>
        {remaining && (
          <p className="sim-remaining tabular">
            <span>Simulated time left</span>
            <strong>{remaining}</strong>
          </p>
        )}
      </div>
      {progress.stage !== 'cancelled' && (
        <>
          <StageScene stage={progress.stage} travel={progress.travel} />
          <div className="sim-track-stage" aria-hidden="true">
            <div className="sim-track-rail">
              <div className="sim-track-fill" style={{ width: `${progress.percent}%` }} />
            </div>
            <div className="sim-track-stops">
              {([[0, 4, 'Kitchen'], [2, 36, 'Preparing'], [3, 68, 'On the way'], [4, 96, 'Delivered']] as const).map(([from, left, label]) => (
                <span key={left} className={`sim-stop ${step >= from ? 'is-lit' : ''}`} style={{ left: `${left}%` }}><small>{label}</small></span>
              ))}
              <span className="sim-marker" style={{ left: `${Math.min(96, Math.max(4, progress.percent))}%` }} />
            </div>
          </div>
        </>
      )}
      {estimate && progress.stage !== 'cancelled' && (
        <p className="sim-eta-note tabular">
          <span>Real-world estimate: <strong>{estimate.text}</strong></span>
          <span className="muted-copy">{estimate.detail}{estimate.spedUp && `. ${estimate.spedUp}`}</span>
        </p>
      )}
    </div>
  )
}

export type Celebration = { orderId: string; kind: 'placed' | 'delivered'; restaurant: string; at: number }

const SPARK_ANGLES = Array.from({ length: 12 }, (_, i) => i * 30)
const CONFETTI_COLORS = ['#f97316', '#22c55e', '#facc15', '#ec4899', '#38bdf8', '#a78bfa']

/** Mounted only for a status change this page observed. Never intercepts input. */
function Confetti({ count, at }: { count: number; at: number }) {
  // Moving between views remounts the banner. Do not replay an effect that already ran.
  const [pieces] = useState(() => Date.now() - at > 1500 || window.matchMedia('(prefers-reduced-motion: reduce)').matches ? [] : Array.from({ length: count }, (_, i) => ({
    left: `${(i + Math.random()) * 100 / count}%`,
    width: `${7 + Math.random() * 6}px`,
    height: `${i % 4 === 0 ? 8 : 12 + Math.random() * 7}px`,
    borderRadius: i % 4 === 0 ? '999px' : '2px',
    background: CONFETTI_COLORS[i % CONFETTI_COLORS.length],
    animationDelay: `${Math.random() * 0.9}s`,
    animationDuration: `${2.6 + Math.random() * 1.8}s`,
    ['--sway' as string]: `${Math.random() * 160 - 80}px`,
    ['--spin' as string]: `${360 + Math.random() * 900}deg`,
  })))
  return createPortal(
    <div className="confetti" aria-hidden="true">{pieces.map((style, i) => <i key={i} style={style} />)}</div>,
    document.body,
  )
}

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
      <SuccessMark />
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
  return <>
    <Confetti key={celebration.at} count={delivered ? 110 : 70} at={celebration.at} />
    {toast ? createPortal(banner, document.body) : banner}
  </>
}
