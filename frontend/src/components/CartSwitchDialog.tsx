import { useRef, useState } from 'react'
import { AccountError } from '../api'
import { ConfirmDialog } from './ConfirmDialog'

export function CartSwitchDialog({ from, count, destination, confirm, cancel }: {
  from: string
  count: number
  destination: string
  confirm: () => Promise<void> | void
  cancel: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const inFlight = useRef(false)
  async function replace() {
    if (inFlight.current) return
    inFlight.current = true
    setBusy(true)
    try {
      await confirm()
    } catch (failure) {
      setError(failure instanceof AccountError && failure.status < 500
        ? failure.message
        : 'The replacement could not be confirmed. Refresh the cart before trying again.')
    } finally {
      inFlight.current = false
      setBusy(false)
    }
  }
  return <ConfirmDialog title="Replace cart?" confirmLabel="Replace cart" busy={busy} error={error}
    message={`Your cart has ${count} ${count === 1 ? 'item' : 'items'} from ${from}. Replace ${count === 1 ? 'it' : 'them'} with ${destination}? Your existing cart restrictions still apply.`}
    onCancel={cancel} onConfirm={() => void replace()} />
}
