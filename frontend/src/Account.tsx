import { type FormEvent, useState } from 'react'
import { account, AccountError } from './api'

const cities = ['Bengaluru', 'Mumbai', 'Delhi', 'Hyderabad', 'Chennai', 'Pune']
const diets = ['veg', 'jain', 'eggetarian', 'nonveg']
type Profile = {
  city: string
  diet: string
  budget: number | null
  allergens: string[]
  unknown_allergens: string[]
  version: number
}
export type Session = { token: string; profile: Profile }

function Preferences({ profile }: { profile?: Profile }) {
  return <>
    <label>City
      <select name="city" required defaultValue={profile?.city ?? ''}>
        <option disabled value="">Select city</option>
        {cities.map(city => <option key={city}>{city}</option>)}
      </select>
    </label>
    <label>Diet
      <select name="diet" required defaultValue={profile?.diet ?? ''}>
        <option disabled value="">Select diet</option>
        {diets.map(diet => <option key={diet}>{diet}</option>)}
      </select>
    </label>
    <label>Allergens (one per line)
      <textarea name="allergens" rows={2} defaultValue={profile?.allergens.join('\n')} />
    </label>
    <label>Default budget in ₹ (optional)
      <input name="budget" type="number" min="1" max="100000" defaultValue={profile?.budget ?? ''} />
    </label>
    {profile && profile.unknown_allergens.length > 0 &&
      <p>Needs clarification — {profile.unknown_allergens.join(', ')}</p>}
  </>
}

export function Account({ session, setSession }: {
  session?: Session
  setSession: (session?: Session) => void
}) {
  const [register, setRegister] = useState(false)
  const [busy, setBusy] = useState(false)
  const [message, setMessage] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const field = (key: string) => String(form.get(key) ?? '')
    const preferences = {
      city: field('city'), diet: field('diet'),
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
          const { token } = await account<{token: string}>('/auth/login', 'POST', undefined, credentials)
          const profile = await account<Profile>('/profile', 'GET', token)
          setSession({ token, profile })
        }
      }
    } catch (error) {
      const status = error instanceof AccountError ? error.status : 0
      if (session && (status === 401 || status === 409)) {
        setSession(undefined)
        setMessage('Your session or profile changed. Sign in again.')
      } else {
        setMessage(status === 429 ? 'Too many attempts. Wait a minute and retry.'
          : status === 401 ? 'Check your email and password.'
          : status === 409 ? 'Registration unavailable. Try signing in.'
          : status === 422 ? 'Check your details and try again.'
          : 'Could not reach your account. Please retry.')
      }
    } finally {
      setBusy(false)
    }
  }

  async function logout() {
    if (!session) return
    setBusy(true)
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
  return <div className="account">
    <h2>{mode}</h2>
    <form key={mode + session?.profile.version} onSubmit={submit}>
      <fieldset disabled={busy}>
        {!session && <>
          <label>Email<input name="email" type="email" autoComplete="username" required /></label>
          <label>Password (15–128 characters)
            <input type="password" name="password" autoComplete={register ? 'new-password' : 'current-password'}
              minLength={15} required />
          </label>
        </>}
        {(session || register) && <Preferences profile={session?.profile} />}
        <button type="submit">{busy ? 'Working…' : session ? 'Save profile' : mode}</button>
        {session ? <button type="button" onClick={logout}>Sign out</button>
          : <button type="button" onClick={() => { setRegister(!register); setMessage('') }}>
            {register ? 'Sign in instead' : 'Create account'}
          </button>}
      </fieldset>
    </form>
    {message && <p role="alert">{message}</p>}
  </div>
}
