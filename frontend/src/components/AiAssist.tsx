import { useId, useState } from 'react'
import { ChevronDown, Sparkles } from 'lucide-react'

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

export const AI_LABEL = { unavailable: 'Local', off: 'Local', ready: 'AI ready', limited: 'AI paused' }

/** One line above the chat. Nothing is sent to an AI service until the customer enables it here. */
export function AiAssist({ data, busy, lapsed, onChange }: {
  data?: AiState
  busy: boolean
  lapsed: boolean
  onChange: () => void
}) {
  const [open, setOpen] = useState(false)
  const details = useId()
  const status = aiStatus(data)
  const on = Boolean(data?.cloudflare_consented)
  if (!data || !on && status !== 'off') return null
  if (!on && data.cloudflare_notice && data.cloudflare_notice !== NOTICE) {
    return (
      <section aria-label="AI assistance" className="ai-strip">
        <p>This page is out of date, so AI can’t be enabled here. Refresh it and sign in again to see the current terms.</p>
      </section>
    )
  }
  if (on && status === 'ready' && !open) {
    return (
      <section aria-label="AI assistance" className="ai-strip is-on">
        <button type="button" className="ai-link" aria-expanded={false} onClick={() => setOpen(true)}>About AI</button>
        <button type="button" className="ai-link" disabled={busy} onClick={onChange}>Turn off AI</button>
      </section>
    )
  }
  return (
    <section aria-label="AI assistance" className="ai-strip">
      <div className="ai-strip-line">
        <Sparkles aria-hidden size={16} className="ai-strip-icon" />
        <p>
          {on && status === 'ready' ? 'AI assistance is on. It helps when Genie isn’t sure what you mean.'
            : on ? 'AI has reached its free limit for now. Genie keeps answering in local mode.'
              : <>{lapsed ? 'AI assistance has turned off. ' : ''}Optional AI help sends ordinary words from some messages to Cloudflare, even most of a short one. By enabling, you accept its <a href={POLICY} target="_blank" rel="noopener noreferrer">AI use rules ↗</a>.</>}
        </p>
        <div className="ai-strip-actions">
          <button type="button" className="ai-link" aria-expanded={open} aria-controls={details} onClick={() => setOpen(value => !value)}>
            {open ? 'Hide details' : 'Details'} <ChevronDown aria-hidden size={13} className={open ? 'is-open' : ''} />
          </button>
          {on
            ? <button type="button" className="btn-soft btn-compact" disabled={busy} onClick={onChange}>Turn off AI</button>
            : <button type="button" className="btn-primary btn-compact" disabled={busy} onClick={onChange}>Enable AI assistance</button>}
        </div>
      </div>
      <div id={details} hidden={!open} className="ai-details">
        <ul>
          <li><strong>Sent to Cloudflare Workers AI:</strong> everyday words from some of your messages, and general context: how many options or cart items you have, your last step and the meal time. In a short message, these words can be most of what you wrote.</li>
          <li><strong>Not sent:</strong> your name, contact details, diet, allergies, prices, cart contents, account or approvals. Filtering is automatic and can’t catch everything, so please keep personal details out of chat.</li>
          <li><strong>What AI can do:</strong> suggest a next step. Genie still checks your limits, and only you can approve an order.</li>
          <li><strong>How long:</strong> for this sign-in only, for up to 1 hour. You can turn it off at any time, and it’s off again when you next sign in.</li>
          <li>Cloudflare may screen requests for abuse and keep operational metrics. Use AI only for lawful simulated ordering. <a href={DATA} target="_blank" rel="noopener noreferrer">How Cloudflare handles data ↗</a></li>
        </ul>
      </div>
    </section>
  )
}
