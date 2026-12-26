import { useEffect, useId, useRef, useState } from 'react'
import { Eye, EyeOff } from 'lucide-react'

/** Hidden by default, and hidden again whenever the form is sent. */
export function PasswordField({ register, shortest, focus = false }: { register: boolean; shortest: number; focus?: boolean }) {
  const [shown, setShown] = useState(false)
  const [length, setLength] = useState(0)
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
      <label htmlFor={id}>Password</label>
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
          aria-describedby={register ? `${id}-hint` : undefined}
          onChange={event => {
            const typed = event.target.value.length
            setLength(typed)
            // Only a new password has rules to explain. A wrong one is simply wrong.
            event.target.setCustomValidity(!register || !typed ? '' : typed < shortest
              ? `Use at least ${shortest} characters. You have ${typed} so far.`
              : typed > 128 ? 'Use at most 128 characters.' : '')
          }}
          required
        />
        <button type="button" className="password-toggle" aria-controls={id} aria-label={shown ? 'Hide password' : 'Show password'}
          title={shown ? 'Hide password' : 'Show password'} onClick={() => setShown(on => !on)}>
          {shown ? <EyeOff aria-hidden size={18} /> : <Eye aria-hidden size={18} />}
        </button>
      </div>
      {register && <small id={`${id}-hint`} className={`field-hint ${length >= shortest ? 'is-met' : ''}`}>
        {length >= shortest ? 'Long enough.' : length ? `${length} of at least ${shortest} characters` : `At least ${shortest} characters. Three or four words together work well.`}
      </small>}
    </div>
  )
}
