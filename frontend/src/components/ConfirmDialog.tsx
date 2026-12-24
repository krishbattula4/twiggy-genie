import { useEffect, useId, useRef } from 'react'
import { createPortal } from 'react-dom'

export function ConfirmDialog({ title, message, confirmLabel, onConfirm, onCancel, busy = false, error }: {
  title: string
  message: string
  confirmLabel: string
  onConfirm: () => void
  onCancel: () => void
  busy?: boolean
  error?: string
}) {
  const description = useId()
  const ref = useRef<HTMLDialogElement>(null)
  const cancelRef = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    const dialog = ref.current!
    const trigger = document.activeElement as HTMLElement | null
    dialog.showModal()
    cancelRef.current?.focus()
    return () => { dialog.close(); trigger?.focus() }
  }, [])
  return createPortal(
    <dialog ref={ref} className="confirm-dialog" aria-label={title} aria-describedby={description} onCancel={event => { event.preventDefault(); if (!busy) onCancel() }}>
      <h2>{title}</h2>
      <p id={description}>{message}</p>
      {error && <p className="inline-alert" role="alert">{error}</p>}
      <div className="confirm-actions">
        <button ref={cancelRef} type="button" className="btn-soft" disabled={busy} onClick={onCancel}>Cancel</button>
        <button type="button" className="btn-primary" disabled={busy || Boolean(error)} onClick={onConfirm}>{busy ? 'Working…' : confirmLabel}</button>
      </div>
    </dialog>, document.body,
  )
}
