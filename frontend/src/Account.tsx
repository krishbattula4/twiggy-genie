import { type FormEvent, useCallback, useEffect, useRef, useState } from 'react'
import { MapPin, ShieldCheck, Trash2, User } from 'lucide-react'
import { account, AccountError, CustomerSession, type LoginResult, waitForReady, type Address, type Profile } from './api'
import { AllergenPicker } from './components/Allergens'
import { PasswordField } from './components/PasswordField'
import { clearStoredMemoryPreference } from './components/PreferenceMemory'
import { DestinationForm, type DestinationPin } from './components/DestinationForm'

const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const diets = ['veg', 'jain', 'eggetarian', 'nonveg']
export type { Profile }
export type Session = { token: CustomerSession; profile: Profile }

function failureDetail(error: unknown) {
  if (error instanceof AccountError) return `HTTP ${error.status}`
  if (error instanceof Error && error.name === 'TimeoutError') return 'request timed out'
  return 'connection or response error'
}

type AccountStage = 'Readiness check' | 'Sign-in' | 'Registration' | 'Profile update'

// Says what to do without stating that the email belongs to someone.
const ACCOUNT_NOT_CREATED = 'We couldn’t create an account with these details. If you already have one, sign in instead.'

function submissionFailure(stage: AccountStage, error: unknown, limited: boolean) {
  const status = error instanceof AccountError ? error.status : 0
  if (limited) {
    const detail = stage === 'Readiness check' ? ' Credentials were not submitted.' : ''
    return `${stage} rate limited (HTTP 429).${detail} Wait before retrying.`
  }
  if (stage === 'Readiness check') return `Service is not ready (${failureDetail(error)}). Credentials were not submitted. Please retry.`
  if (stage === 'Sign-in' && status === 401) return 'Sign-in rejected (HTTP 401). Check your email and password.'
  if (status === 422) return 'Check your details and try again.'
  if (stage === 'Registration') {
    if (status === 409) return ACCOUNT_NOT_CREATED
    return `Registration could not be confirmed (${failureDetail(error)}). Try signing in if your account was created.`
  }
  if (stage === 'Profile update') return `Profile update could not be confirmed (${failureDetail(error)}). Check your profile before trying again.`
  return `${stage} failed (${failureDetail(error)}). Please retry.`
}

function Preferences({ profile }: { profile?: Profile }) {
  return (
    <>
      <label>
        City
        <select name="city" required defaultValue={profile?.city ?? ''}>
          <option disabled value="">Select city</option>
          {cities.map(city => <option key={city}>{city}</option>)}
        </select>
      </label>
      <label>
        Diet
        <select name="diet" required defaultValue={profile?.diet ?? ''}>
          <option disabled value="">Select diet</option>
          {diets.map(diet => <option key={diet}>{diet}</option>)}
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

function SavedAddresses({
  token,
  profileCity,
  refreshKey,
  onChange,
}: {
  token: CustomerSession
  profileCity: string
  refreshKey: number
  onChange?: () => void
}) {
  const [list, setList] = useState<Address[]>([])
  const [busyId, setBusyId] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [adding, setAdding] = useState(false)

  const load = useCallback(async () => {
    try {
      const items = await account<Address[]>('/addresses', 'GET', token)
      setList(items)
      setNote('')
    } catch {
      setNote('Could not load saved addresses.')
    }
  }, [token])

  useEffect(() => {
    void load()
  }, [load, refreshKey])

  async function setDefault(id: string) {
    setBusyId(id)
    setNote('')
    try {
      await account<Address>(`/addresses/${encodeURIComponent(id)}/default`, 'PUT', token)
      await load()
      onChange?.()
    } catch {
      setNote('Could not update default destination.')
    } finally {
      setBusyId(null)
    }
  }

  async function remove(id: string) {
    setBusyId(id)
    setNote('')
    try {
      await account(`/addresses/${encodeURIComponent(id)}`, 'DELETE', token)
      await load()
      onChange?.()
    } catch {
      setNote('Could not remove destination.')
    } finally {
      setBusyId(null)
    }
  }

  async function save(pin: DestinationPin) {
    setBusyId('new'); setNote('')
    try {
      await account('/addresses', 'POST', token, { city: profileCity, ...pin, make_default: true })
      setAdding(false)
      await load(); onChange?.()
    } catch { setNote('Could not save destination. Refresh before retrying.') }
    finally { setBusyId(null) }
  }

  return (
    <div className="saved-addresses">
      <h3 className="sub-heading">
        <MapPin aria-hidden size={15} />
        <span>Saved destinations</span>
      </h3>
      <p className="muted-copy">
        Choose a saved pin or an explicit city simulation. Add a location or manual pin here or in the cart.
      </p>
      <button type="button" className="btn-soft" disabled={busyId !== null} onClick={() => { void (async () => {
        setBusyId('simulated'); setNote('')
        try { await account<Address>('/addresses/simulated', 'POST', token); await load(); onChange?.() }
        catch { setNote('Could not select a simulated destination.') }
        finally { setBusyId(null) }
      })() }}>Use simulated {profileCity} destination</button>
      {!adding && <button type="button" className="btn-soft" disabled={busyId !== null} onClick={() => setAdding(true)}>Add destination</button>}
      {adding && <fieldset disabled={busyId !== null}><DestinationForm key={profileCity} city={profileCity} onSave={pin => void save(pin)} onCancel={() => setAdding(false)} /></fieldset>}
      {note && <p className="inline-warn" role="alert">{note}</p>}
      {!list.length ? (
        <p className="muted-copy">No saved destinations in {profileCity}.</p>
      ) : (
        <ul className="address-list">
          {list.map(addr => (
            <li key={addr.id} className={`address-item ${addr.is_default ? 'is-default' : ''}`}>
              <div>
                <strong>{addr.address_text ?? 'Simulated destination'}</strong>
                <p className="muted-copy">
                  {addr.city}
                  {addr.is_default ? ' · Default' : ''}
                  {addr.source === 'user' ? ' · Unverified pin' : ' · Simulated'}
                </p>
              </div>
              <div className="address-actions">
                {!addr.is_default && addr.city === profileCity && (
                  <button
                    type="button"
                    className="btn-soft"
                    disabled={busyId !== null}
                    onClick={() => void setDefault(addr.id)}
                  >
                    Set default
                  </button>
                )}
                <button
                  type="button"
                  className="btn-ghost"
                  disabled={busyId !== null}
                  onClick={() => void remove(addr.id)}
                  aria-label={`Remove ${addr.address_text ?? 'destination'}`}
                >
                  <Trash2 aria-hidden size={14} />
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export function Account({
  session,
  setSession,
  addressRefresh = 0,
  onAddressChange,
  notice,
  onNotice,
  signingOut = false,
  onSigningOut,
}: {
  session?: Session
  setSession: (session?: Session) => void
  onAddressChange?: () => void
  addressRefresh?: number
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
  const [knownEmail, setKnownEmail] = useState('')
  const [progress, setProgress] = useState('')
  const [pendingToken, setPendingToken] = useState<CustomerSession>()
  const [retryAt, setRetryAt] = useState(0)
  const [localMessage, setLocalMessage] = useState('')
  const message = onNotice ? (notice ?? '') : localMessage
  const setMessage = onNotice ?? setLocalMessage

  useEffect(() => () => authAttempt.current?.abort(), [])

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

  async function finishSignIn(token: CustomerSession, signal: AbortSignal) {
    setProgress('Loading your profile…')
    try {
      const profile = await account<Profile>('/profile', 'GET', token, undefined, signal)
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
        setMessage(`Sign-in succeeded, but profile access was rejected (${failureDetail(error)}). Sign in again.`)
      } else {
        // The issued token remains in memory. Retrying only this GET avoids a second login POST.
        setPendingToken(token)
        setMessage(rateLimit(error)
          ? 'Sign-in succeeded, but profile loading was rate limited (HTTP 429). Wait before retrying the profile.'
          : `Sign-in succeeded, but profile loading failed (${failureDetail(error)}). Retry loading your profile.`)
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
    let stage: AccountStage = session ? 'Profile update' : 'Readiness check'
    try {
      if (session) {
        setProgress('Saving your profile…')
        const profile = await account<Profile>('/profile', 'PUT', session.token,
          { ...preferences, version: session.profile.version }, signal)
        signal.throwIfAborted()
        setSession({ ...session, profile })
        setMessage(profile.unknown_allergens.length
          ? 'Profile saved. Ordering stays paused until every allergy is clarified.' : 'Profile saved.')
      } else if (pendingToken) {
        await finishSignIn(pendingToken, signal)
      } else {
        const credentials = { email: field('email'), password: field('password') }
        await waitForReady((attempt, total) => setProgress(attempt === 1
          ? 'Checking service and database readiness…'
          : `Waiting for service and database readiness (check ${attempt} of ${total})…`), signal)
        signal.throwIfAborted()
        if (register) {
          stage = 'Registration'
          setProgress('Creating your account…')
          await account('/auth/register', 'POST', undefined, { ...credentials, ...preferences }, signal)
          signal.throwIfAborted()
          setRegister(false)
          setMessage('Account created. Sign in to continue.')
        } else {
          stage = 'Sign-in'
          setProgress('Signing in…')
          const login = await account<LoginResult>('/auth/login', 'POST', undefined, credentials, signal)
          signal.throwIfAborted()
          const { token } = login
          if (typeof token !== 'string' || !token || token.length > 2048) throw new Error('Unexpected sign-in response')
          await finishSignIn(new CustomerSession(login), signal)
        }
      }
    } catch (error) {
      if (signal.aborted) return
      const status = error instanceof AccountError ? error.status : 0
      if (session && (status === 401 || status === 409)) {
        clearStoredMemoryPreference()
        session.token.clear()
        setMessage('Your session or profile changed. Sign in again.')
      } else {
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
  function signInInstead() {
    setKnownEmail(form.current?.querySelector<HTMLInputElement>('input[name=email]')?.value.trim() ?? '')
    setRegister(false)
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
      setMessage('Signed out.')
    } catch {
      setMessage('Signed out locally. Server revocation could not be confirmed.')
    } finally {
      inFlight.current = false
      setBusy(false)
      onSigningOut?.(false)
    }
  }

  const mode = session ? 'Your profile' : pendingToken ? 'Finish sign-in' : register ? 'Create account' : 'Sign in'
  return (
    <div className={session ? 'account account-signed-in' : 'account'}>
      <div className="section-head">
        <h2 className="panel-heading">
          {session ? <User aria-hidden size={18} /> : <ShieldCheck aria-hidden size={18} />}
          <span>{mode}</span>
        </h2>
        {session && (
          <span className="badge badge-accent">v{session.profile.version}</span>
        )}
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
              <PasswordField register={register} focus={Boolean(knownEmail)} />
            </>
          )}
          {(session || register) && <Preferences profile={session?.profile} />}
          <div className="account-actions">
            <button type="submit" className="btn-primary">
              {busy ? 'Working…' : session ? 'Save profile' : pendingToken ? 'Retry profile' : mode}
            </button>
            {session ? (
              <button type="button" className="btn-soft" onClick={logout}>Sign out</button>
            ) : pendingToken ? (
              <button type="button" className="btn-soft" onClick={() => { setPendingToken(undefined); setMessage('Sign in again to continue.') }}>
                Start over
              </button>
            ) : (
              <button
                type="button"
                className="btn-soft"
                onClick={() => { setKnownEmail(''); setRegister(!register); setMessage('') }}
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
        <button type="button" className="btn-soft" disabled={busy} onClick={signInInstead}>Sign in with this email</button>
      )}
      {session && (
        <SavedAddresses
          token={session.token}
          profileCity={session.profile.city}
          refreshKey={addressRefresh}
          onChange={onAddressChange}
        />
      )}
    </div>
  )
}
