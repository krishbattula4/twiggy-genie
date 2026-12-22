import { type FormEvent, useCallback, useEffect, useState } from 'react'
import { MapPin, ShieldCheck, Trash2, User } from 'lucide-react'
import { account, AccountError, type Address, type Profile } from './api'
import { clearStoredMemoryPreference } from './components/PreferenceMemory'

const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const diets = ['veg', 'jain', 'eggetarian', 'nonveg']
export type { Profile }
export type Session = { token: string; profile: Profile }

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
      <label>
        Allergens (one per line)
        <textarea name="allergens" rows={2} defaultValue={profile?.allergens.join('\n')} />
      </label>
      <label>
        Default budget in ₹ (optional)
        <input name="budget" type="number" min="1" max="100000" defaultValue={profile?.budget ?? ''} />
      </label>
      {profile && profile.unknown_allergens.length > 0 && (
        <p className="inline-warn">
          Needs clarification — {profile.unknown_allergens.join(', ')}
        </p>
      )}
    </>
  )
}

function SavedAddresses({
  token,
  profileCity,
  refreshKey,
  onChange,
}: {
  token: string
  profileCity: string
  refreshKey: number
  onChange?: () => void
}) {
  const [list, setList] = useState<Address[]>([])
  const [busyId, setBusyId] = useState<string | null>(null)
  const [note, setNote] = useState('')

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

  return (
    <div className="saved-addresses">
      <h3 className="sub-heading">
        <MapPin aria-hidden size={15} />
        <span>Saved destinations</span>
      </h3>
      <p className="muted-copy">
        Coordinates are user-supplied and unverified. Add a destination from the cart when missing.
      </p>
      {note && <p className="inline-warn">{note}</p>}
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
                    disabled={busyId === addr.id}
                    onClick={() => void setDefault(addr.id)}
                  >
                    Set default
                  </button>
                )}
                <button
                  type="button"
                  className="btn-ghost"
                  disabled={busyId === addr.id}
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
}: {
  session?: Session
  setSession: (session?: Session) => void
  onAddressChange?: () => void
  addressRefresh?: number
  notice?: string
  onNotice?: (text: string) => void
}) {
  const [register, setRegister] = useState(false)
  const [busy, setBusy] = useState(false)
  const [localMessage, setLocalMessage] = useState('')
  const message = onNotice ? (notice ?? '') : localMessage
  const setMessage = onNotice ?? setLocalMessage

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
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
    try {
      if (session) {
        const profile = await account<Profile>('/profile', 'PUT', session.token,
          { ...preferences, version: session.profile.version })
        setSession({ ...session, profile })
        setMessage('Profile saved.')
      } else {
        const credentials = { email: field('email'), password: field('password') }
        if (register) {
          await account('/auth/register', 'POST', undefined, { ...credentials, ...preferences })
          setRegister(false)
          setMessage('Account created. Sign in to continue.')
        } else {
          const { token } = await account<{ token: string }>('/auth/login', 'POST', undefined, credentials)
          const profile = await account<Profile>('/profile', 'GET', token)
          setSession({ token, profile })
        }
      }
    } catch (error) {
      const status = error instanceof AccountError ? error.status : 0
      if (session && (status === 401 || status === 409)) {
        clearStoredMemoryPreference()
        setSession(undefined)
        setMessage('Your session or profile changed. Sign in again.')
      } else {
        setMessage(
          status === 429 ? 'Too many attempts. Wait a minute and retry.'
            : status === 401 ? 'Check your email and password.'
              : status === 409 ? 'Registration unavailable. Try signing in.'
                : status === 422 ? 'Check your details and try again.'
                  : 'Could not reach your account. Please retry.',
        )
      }
    } finally {
      setBusy(false)
    }
  }

  async function logout() {
    if (!session) return
    setBusy(true)
    clearStoredMemoryPreference()
    setSession(undefined)
    try {
      await account('/auth/logout', 'POST', session.token)
      setMessage('Signed out.')
    } catch {
      setMessage('Signed out locally. Server revocation could not be confirmed.')
    } finally {
      setBusy(false)
    }
  }

  const mode = session ? 'Your profile' : register ? 'Create account' : 'Sign in'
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

      <form key={mode + session?.profile.version} onSubmit={submit} className="account-form">
        <fieldset disabled={busy} className="account-fields">
          {!session && (
            <>
              <label>
                Email
                <input name="email" type="email" autoComplete="username" required />
              </label>
              <label>
                Password (15–128 characters)
                <input
                  type="password"
                  name="password"
                  autoComplete={register ? 'new-password' : 'current-password'}
                  minLength={15}
                  required
                />
              </label>
            </>
          )}
          {(session || register) && <Preferences profile={session?.profile} />}
          <div className="account-actions">
            <button type="submit" className="btn-primary">
              {busy ? 'Working…' : session ? 'Save profile' : mode}
            </button>
            {session ? (
              <button type="button" className="btn-soft" onClick={logout}>Sign out</button>
            ) : (
              <button
                type="button"
                className="btn-soft"
                onClick={() => { setRegister(!register); setMessage('') }}
              >
                {register ? 'Sign in instead' : 'Create account'}
              </button>
            )}
          </div>
        </fieldset>
      </form>
      {message && <p className="account-message" role="alert">{message}</p>}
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
