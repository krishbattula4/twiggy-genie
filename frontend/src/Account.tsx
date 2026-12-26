import { type FormEvent, useEffect, useRef, useState } from 'react'
import { ShieldCheck, User } from 'lucide-react'
import { account, AccountError, CustomerSession, dietName, forgetReady, type LoginResult, recentlyReady, waitForReady, type Address, type Profile } from './api'
import { AllergenPicker } from './components/Allergens'
import { PasswordField } from './components/PasswordField'
import { clearStoredMemoryPreference } from './components/PreferenceMemory'
import { ensurePlace } from './components/DeliveryPlace'

const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const diets = ['veg', 'jain', 'eggetarian', 'nonveg']
export type { Profile }
export type Session = { token: CustomerSession; profile: Profile }

type AccountStage = 'Readiness check' | 'Sign-in' | 'Registration' | 'Profile update'

// Says what to do without stating that the email belongs to someone.
const ACCOUNT_NOT_CREATED = 'We couldn’t create an account with these details. If you already have one, sign in instead.'
const SHORTEST = 15
const waking = (attempt: number) => attempt === 1 ? 'Connecting…' : 'Still waking up. The first visit can take up to a minute…'

/** What happened and what to do next. Nothing here depends on whether an email has an account. */
function submissionFailure(stage: AccountStage, error: unknown, limited: boolean) {
  const status = error instanceof AccountError ? error.status : 0
  if (limited) return `Too many tries in a short time.${stage === 'Readiness check' ? ' Your details weren’t sent.' : ''} Please wait a minute, then try again.`
  if (stage === 'Readiness check') return 'Twiggy Genie isn’t answering right now. Your details weren’t sent. Please try again in a moment.'
  if (stage === 'Sign-in' && (status === 401 || status === 422)) return 'That email and password don’t match. Check both and try again, or create an account if you’re new.'
  if (status === 422) return 'Something in the form needs another look. Check your email, password and choices, then try again.'
  if (stage === 'Registration') {
    if (status === 409) return ACCOUNT_NOT_CREATED
    return 'The connection dropped, so we can’t tell whether your account was created. Try signing in first.'
  }
  if (stage === 'Profile update') return 'We couldn’t confirm your changes. Check your connection, then try again.'
  return 'We couldn’t sign you in. Check your connection, then try again.'
}

function Preferences({ profile }: { profile?: Profile }) {
  return (
    <>
      <label>
        City
        <select name="city" required defaultValue={profile?.city ?? ''}>
          <option disabled value="">Choose your city</option>
          {cities.map(city => <option key={city}>{city}</option>)}
        </select>
        {!profile && <small className="field-hint">You’ll start with a simulated delivery address in the city centre, not your own. Change it any time.</small>}
      </label>
      <label>
        Diet
        <select name="diet" required defaultValue={profile?.diet ?? ''}>
          <option disabled value="">Choose your diet</option>
          {diets.map(diet => <option key={diet} value={diet}>{dietName(diet)}</option>)}
        </select>
      </label>
      <AllergenPicker profile={profile} />
      <label>
        Default budget in ₹ (optional)
        <input name="budget" type="number" min="1" max="100000" defaultValue={profile?.budget ?? ''} />
      </label>
    </>
  )
}

export function Account({
  session,
  setSession,
  notice,
  onNotice,
  signingOut = false,
  onSigningOut,
}: {
  session?: Session
  setSession: (session?: Session) => void
  notice?: string
  onNotice?: (text: string) => void
  signingOut?: boolean
  onSigningOut?: (pending: boolean) => void
}) {
  const [register, setRegister] = useState(false)
  const [busy, setBusy] = useState(false)
  const inFlight = useRef(false)
  const authAttempt = useRef<AbortController | null>(null)
  const form = useRef<HTMLFormElement>(null)
  const warm = useRef<Promise<void> | undefined>(undefined)
  const warmTry = useRef(1)
  const [knownEmail, setKnownEmail] = useState('')
  const [progress, setProgress] = useState('')
  const [pendingToken, setPendingToken] = useState<CustomerSession>()
  const [retryAt, setRetryAt] = useState(0)
  const [localMessage, setLocalMessage] = useState('')
  const message = onNotice ? (notice ?? '') : localMessage
  const setMessage = onNotice ?? setLocalMessage

  useEffect(() => () => authAttempt.current?.abort(), [])

  // Wake a sleeping server while the form is filled in, so signing in doesn't wait for it.
  useEffect(() => {
    if (session || recentlyReady()) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      const checking = waitForReady(attempt => {
        warmTry.current = attempt
        if (inFlight.current) setProgress(waking(attempt))
      }, controller.signal).finally(() => { warm.current = undefined })
      checking.catch(() => undefined)
      warm.current = checking
    }, 0)
    return () => { window.clearTimeout(timer); controller.abort() }
  }, [session])

  useEffect(() => {
    if (!retryAt) return
    const timer = window.setTimeout(() => setRetryAt(0), Math.max(0, retryAt - Date.now()))
    return () => window.clearTimeout(timer)
  }, [retryAt])

  function rateLimit(error: unknown) {
    if (error instanceof AccountError && error.status === 429) {
      setRetryAt(Date.now() + error.retryAfterMs)
      return true
    }
    return false
  }

  async function finishSignIn(token: CustomerSession, signal: AbortSignal, isNew = false) {
    setProgress('Getting things ready…')
    try {
      const [profile] = await Promise.all([
        account<Profile>('/profile', 'GET', token, undefined, signal),
        // The page tries again if this one fails. It never blocks signing in.
        isNew && account<Address>('/addresses/simulated', 'POST', token, undefined, signal).catch(() => undefined),
      ])
      signal.throwIfAborted()
      if (!profile || typeof profile.city !== 'string' || typeof profile.diet !== 'string'
          || typeof profile.version !== 'number' || !Array.isArray(profile.allergens)
          || !Array.isArray(profile.unknown_allergens)) {
        throw new Error('Unexpected profile response')
      }
      setPendingToken(undefined)
      setKnownEmail('')
      setSession({ token, profile })
    } catch (error) {
      if (signal.aborted) return
      const status = error instanceof AccountError ? error.status : 0
      if (status === 401 || status === 403) {
        setPendingToken(undefined)
        setMessage('We couldn’t open your profile. Please sign in again.')
      } else {
        // The issued token remains in memory. Retrying only this GET avoids a second login POST.
        setPendingToken(token)
        setMessage(rateLimit(error)
          ? 'You’re signed in, but the service is busy. Wait a minute, then choose Try again.'
          : 'You’re signed in, but your profile didn’t load. Choose Try again.')
      }
    }
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (inFlight.current || signingOut || retryAt) return
    inFlight.current = true
    const controller = new AbortController()
    if (!session) authAttempt.current = controller
    const signal = controller.signal
    const form = new FormData(event.currentTarget)
    const field = (key: string) => String(form.get(key) ?? '')
    const preferences = {
      city: field('city'),
      diet: field('diet'),
      allergens: field('allergens').split('\n').map(s => s.trim()).filter(Boolean),
      budget: field('budget') ? Number(field('budget')) : null,
    }
    setBusy(true)
    setMessage('')
    let created = ''
    let stage: AccountStage = session ? 'Profile update' : 'Readiness check'
    try {
      if (session) {
        setProgress('Saving your profile…')
        const profile = await account<Profile>('/profile', 'PUT', session.token,
          { ...preferences, version: session.profile.version }, signal)
        signal.throwIfAborted()
        // A new city needs its own address. The page tries again if this one fails.
        if (profile.city !== session.profile.city) await ensurePlace(session.token, profile.city).catch(() => undefined)
        setSession({ ...session, profile })
        setMessage(profile.unknown_allergens.length
          ? 'Profile saved. Ordering stays paused until every allergy is clarified.'
          : profile.city !== session.profile.city ? `Profile saved. Genie now shows restaurants in ${profile.city}.` : 'Profile saved.')
      } else if (pendingToken) {
        await finishSignIn(pendingToken, signal)
      } else {
        const credentials = { email: field('email'), password: field('password') }
        if (!recentlyReady()) {
          if (warm.current) {
            setProgress(waking(warmTry.current))
            await warm.current
          } else await waitForReady(attempt => setProgress(waking(attempt)), signal)
          signal.throwIfAborted()
        }
        if (register) {
          stage = 'Registration'
          setProgress('Creating your account…')
          await account('/auth/register', 'POST', undefined, { ...credentials, ...preferences }, signal)
          signal.throwIfAborted()
          created = credentials.email
        }
        stage = 'Sign-in'
        setProgress('Signing you in…')
        const login = await account<LoginResult>('/auth/login', 'POST', undefined, credentials, signal)
        signal.throwIfAborted()
        const { token } = login
        if (typeof token !== 'string' || !token || token.length > 2048) throw new Error('Unexpected sign-in response')
        await finishSignIn(new CustomerSession(login), signal, register)
      }
    } catch (error) {
      if (signal.aborted) return
      const status = error instanceof AccountError ? error.status : 0
      if (session && (status === 401 || status === 409)) {
        clearStoredMemoryPreference()
        session.token.clear()
        setMessage('Your session ended or your profile was changed elsewhere. Please sign in again.')
      } else if (created) {
        // The account exists. Only the automatic sign-in failed, so never send people back to sign-up.
        setKnownEmail(created)
        setRegister(false)
        rateLimit(error)
        setMessage('Your account is ready. Sign in to start.')
      } else {
        if (!(error instanceof AccountError) || error.status >= 500) forgetReady()
        setMessage(submissionFailure(stage, error, rateLimit(error)))
      }
    } finally {
      inFlight.current = false
      authAttempt.current = null
      if (!signal.aborted) {
        setBusy(false)
        setProgress('')
      }
    }
  }

  /** Keeps the typed email only, in memory. The password is never carried over. */
  function show(next: 'register' | 'sign-in') {
    setKnownEmail(form.current?.querySelector<HTMLInputElement>('input[name=email]')?.value.trim() ?? '')
    setRegister(next === 'register')
    setMessage('')
  }

  async function logout() {
    if (!session || inFlight.current) return
    inFlight.current = true
    setBusy(true)
    setMessage('')
    onSigningOut?.(true)
    clearStoredMemoryPreference()
    setSession(undefined)
    try {
      await session.token.logout()
      setMessage('You’re signed out.')
    } catch {
      setMessage('You’re signed out on this device. We couldn’t reach the server to end your other sessions.')
    } finally {
      inFlight.current = false
      setBusy(false)
      onSigningOut?.(false)
    }
  }

  const mode = session ? 'Your profile' : pendingToken ? 'Almost there' : register ? 'Create account' : 'Sign in'
  return (
    <div className={session ? 'account account-signed-in' : 'account'}>
      <div className="section-head">
        <h2 className="panel-heading">
          {session ? <User aria-hidden size={18} /> : <ShieldCheck aria-hidden size={18} />}
          <span>{mode}</span>
        </h2>
      </div>

      {!session && window.location.hash.startsWith('#group=') && (
        <p className="invite-note">You’ve been invited to a group order. Sign in or create an account to join it.</p>
      )}

      <form ref={form} key={mode + session?.profile.version} onSubmit={submit} className="account-form">
        <fieldset disabled={busy || signingOut || Boolean(retryAt)} className="account-fields">
          {!session && !pendingToken && (
            <>
              <label>
                Email
                <input name="email" type="email" autoComplete="username" defaultValue={knownEmail} required />
              </label>
              <PasswordField register={register} shortest={SHORTEST} focus={Boolean(knownEmail)} />
            </>
          )}
          {(session || register) && <Preferences profile={session?.profile} />}
          <div className="account-actions">
            <button type="submit" className="btn-primary">
              {busy ? 'One moment…' : session ? 'Save profile' : pendingToken ? 'Try again' : mode}
            </button>
            {session ? (
              <button type="button" className="btn-soft" onClick={logout}>Sign out</button>
            ) : pendingToken ? (
              <button type="button" className="btn-soft" onClick={() => { setPendingToken(undefined); setMessage('Please sign in again.') }}>
                Start over
              </button>
            ) : (
              <button
                type="button"
                className="btn-soft"
                onClick={() => show(register ? 'sign-in' : 'register')}
              >
                {register ? 'Sign in instead' : 'Create account'}
              </button>
            )}
          </div>
        </fieldset>
      </form>
      {(progress || signingOut) && <p className="muted-copy" role="status">{signingOut ? 'Signing out…' : progress}</p>}
      {message && <p className="account-message" role="alert">{message}</p>}
      {register && !session && message === ACCOUNT_NOT_CREATED && (
        <button type="button" className="btn-soft" disabled={busy} onClick={() => show('sign-in')}>Sign in with this email</button>
      )}
      {session && <p className="muted-copy">To protect your account, refreshing or closing this page signs you out. Your cart, addresses and orders are kept.</p>}
    </div>
  )
}
