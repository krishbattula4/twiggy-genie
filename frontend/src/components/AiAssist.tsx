import { useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { ChevronDown, X } from 'lucide-react'

export type AiState = {
  ai: boolean
  ai_status?: 'unavailable' | 'off' | 'ready' | 'limited'
  cloudflare_offer?: boolean
  cloudflare_consented?: boolean
  cloudflare_until?: string | null
  cloudflare_notice?: string
}

/** The text below. Change this with every change of meaning: the server refuses older versions. */
export const NOTICE = 'workers-ai-v2'

const POLICY = 'https://www.cloudflare.com/service-specific-terms-other-terms/#cloudflare-ai-services-acceptable-use-policy'
const DATA = 'https://developers.cloudflare.com/workers-ai/platform/data-usage/'

/** What AI can do right now. A server that sends no status is read from its older fields. */
export function aiStatus(data?: AiState): NonNullable<AiState['ai_status']> {
  if (!data) return 'unavailable'
  if (data.ai_status) return data.ai_status
  return data.ai ? 'ready' : data.cloudflare_offer ? 'off' : 'unavailable'
}

/** The mode always comes first. The rest drops away only when the header has almost no height. */
const LABEL = {
  unavailable: ['Local', ' · AI unavailable'], off: ['Local', ' · AI off'], ready: ['AI on', ''], limited: ['AI paused', ''],
} as const

const NOW = {
  unavailable: 'AI assistance isn’t available right now. Genie answers in local mode, and ordering works as usual.',
  off: 'AI is off. Genie answers in local mode, and nothing is sent to an AI service.',
  ready: 'AI assistance is on. It helps when Genie isn’t sure what you mean.',
  limited: 'AI has reached its free limit for now. Genie keeps answering in local mode.',
}

/** The status in the header. It only opens the terms: nothing is turned on until the button inside them is used. */
export function AiAssist({ data, busy, lapsed, hidden, onChange }: {
  data?: AiState
  busy: boolean
  lapsed: boolean
  hidden: boolean
  /** Resolves to whether the server confirmed the change. */
  onChange: () => Promise<boolean>
}) {
  const [open, setOpen] = useState(false)
  const status = aiStatus(data)
  const ended = lapsed && status === 'off'
  const [mode, rest] = ended ? ['Local', ' · AI turned off'] : LABEL[status]
  useEffect(() => { if (hidden) setOpen(false) }, [hidden])
  return (
    <>
      <button type="button" className={`ai-status is-${status}`} aria-haspopup="dialog" aria-expanded={open} disabled={!data} onClick={() => setOpen(true)}>
        <i aria-hidden="true" />
        <span>{mode}{rest && <span className="ai-status-rest">{rest}</span>}</span>
        <span className="sr-only">. AI settings and privacy</span>
        <ChevronDown aria-hidden size={13} />
      </button>
      <span className="sr-only" role="status">{ended ? 'AI assistance has turned off. Genie answers in local mode.' : ''}</span>
      {open && data && <AiTerms data={data} status={status} busy={busy} ended={ended} onChange={onChange} onClose={() => setOpen(false)} />}
    </>
  )
}

function AiTerms({ data, status, busy, ended, onChange, onClose }: {
  data: AiState
  status: NonNullable<AiState['ai_status']>
  busy: boolean
  ended: boolean
  onChange: () => Promise<boolean>
  onClose: () => void
}) {
  const [failed, setFailed] = useState(false)
  const ref = useRef<HTMLDialogElement>(null)
  const title = useId()
  const now = useId()
  const on = Boolean(data.cloudflare_consented)
  const outdated = !on && Boolean(data.cloudflare_notice) && data.cloudflare_notice !== NOTICE
  useEffect(() => {
    const dialog = ref.current!
    const trigger = document.activeElement as HTMLElement | null
    dialog.showModal()
    // The start of the terms, not a button: Enter must never accept them unread.
    dialog.querySelector<HTMLElement>('h2')?.focus()
    return () => { dialog.close(); trigger?.focus() }
  }, [])
  async function change() {
    setFailed(false)
    if (await onChange()) onClose()
    else setFailed(true)
  }
  return createPortal(
    <dialog
      ref={ref} className="ai-sheet" aria-labelledby={title} aria-describedby={now}
      onCancel={event => { event.preventDefault(); onClose() }}
      onClick={event => { if (event.target === event.currentTarget) onClose() }}
    >
      <div className="ai-sheet-panel">
        <header>
          <h2 id={title} tabIndex={-1}>AI assistance</h2>
          <button type="button" className="icon-btn" aria-label="Close AI assistance" onClick={onClose}><X aria-hidden size={18} /></button>
        </header>
        <div className="ai-sheet-body" role="region" aria-label="What AI assistance does" tabIndex={0}>
          <p id={now} className={`ai-sheet-now is-${status}`}>
            {ended && 'AI assistance has turned off. '}{outdated ? 'This page is out of date, so AI can’t be enabled here. Refresh it and sign in again to see the current terms.' : NOW[status]}
          </p>
          {!outdated && <>
            <p>Optional AI help sends ordinary words from some messages to Cloudflare, even most of a short one.</p>
            <ul>
              <li><strong>Sent to Cloudflare Workers AI:</strong> everyday words from some of your messages, and general context: how many options or cart items you have, your last step and the meal time. In a short message, these words can be most of what you wrote.</li>
              <li><strong>Not sent:</strong> your name, contact details, diet, allergies, prices, cart contents, account or approvals. Filtering is automatic and can’t catch everything, so please keep personal details out of chat.</li>
              <li><strong>What AI can do:</strong> suggest a next step. Genie still checks your limits, and only you can approve an order.</li>
              <li><strong>How long:</strong> for this sign-in only, for up to 1 hour. You can turn it off at any time, and it’s off again when you next sign in.</li>
              <li>Cloudflare may screen requests for abuse and keep operational metrics. Use AI only for lawful simulated ordering. <a href={DATA} target="_blank" rel="noopener noreferrer">How Cloudflare handles data ↗</a></li>
            </ul>
          </>}
        </div>
        {!outdated && <footer>
          {failed && <p className="inline-alert" role="alert">Couldn’t confirm the change. Close this and refresh the conversation to check the AI status.</p>}
          {on
            ? <p>You accepted Cloudflare’s <a href={POLICY} target="_blank" rel="noopener noreferrer">AI use rules ↗</a>.</p>
            : status === 'off'
              ? <p>By enabling, you accept Cloudflare’s <a href={POLICY} target="_blank" rel="noopener noreferrer">AI use rules ↗</a>.</p>
              : <p>Cloudflare’s <a href={POLICY} target="_blank" rel="noopener noreferrer">AI use rules ↗</a> apply whenever AI is on.</p>}
          <div className="ai-sheet-actions">
            {on
              ? <button type="button" className="btn-soft" disabled={busy} onClick={() => void change()}>Turn off AI</button>
              : status === 'off' && <>
                <button type="button" className="btn-soft" onClick={onClose}>Not now</button>
                <button type="button" className="btn-primary" disabled={busy} onClick={() => void change()}>Enable AI assistance</button>
              </>}
          </div>
        </footer>}
      </div>
    </dialog>, document.body,
  )
}
