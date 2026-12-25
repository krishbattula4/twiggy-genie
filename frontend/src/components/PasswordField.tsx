import { useEffect, useId, useRef, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'

/** Hidden by default, and hidden again whenever the form is sent. */
export function PasswordField({ register, focus = false }: { register: boolean; focus?: boolean }) {
  const [shown, setShown] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const id = useId()

  useEffect(() => { if (focus) input.current?.focus() }, [focus])

  useEffect(() => {
    const form = input.current?.form
    const hide = () => setShown(false)
    form?.addEventListener('submit', hide)
    return () => form?.removeEventListener('submit', hide)
  }, [])

  return (
    <div className="password-field">
      <label htmlFor={id}>Password (15–128 characters)</label>
      <div className="password-box">
        <input
          ref={input}
          id={id}
          type={shown ? 'text' : 'password'}
          name="password"
          autoComplete={register ? 'new-password' : 'current-password'}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          minLength={15}
          required
        />
        <button type="button" className="password-toggle" aria-controls={id} aria-label={shown ? 'Hide password' : 'Show password'}
          title={shown ? 'Hide password' : 'Show password'} onClick={() => setShown(on => !on)}>
          {shown ? <EyeOff aria-hidden size={18} /> : <Eye aria-hidden size={18} />}
        </button>
      </div>
    </div>
  )
}
