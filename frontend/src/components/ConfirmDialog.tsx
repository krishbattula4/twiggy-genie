import { useEffect, useRef } from 'react'
import { createPortal } from 'react-dom'

export function ConfirmDialog({ title, message, confirmLabel, onConfirm, onCancel }: {
  title: string
  message: string
  confirmLabel: string
  onConfirm: () => void
  onCancel: () => void
}) {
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
    <dialog ref={ref} className="confirm-dialog" aria-label={title} onCancel={event => { event.preventDefault(); onCancel() }}>
      <h2>{title}</h2>
      <p>{message}</p>
      <div className="confirm-actions">
        <button ref={cancelRef} type="button" className="btn-soft" onClick={onCancel}>Cancel</button>
        <button type="button" className="btn-primary" onClick={onConfirm}>{confirmLabel}</button>
      </div>
    </dialog>, document.body,
  )
}
