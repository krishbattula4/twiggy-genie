import { type MouseEvent, type ReactNode, StrictMode, useEffect, useState, useSyncExternalStore } from 'react'
import { createRoot } from 'react-dom/client'
import { ShieldCheck, Sparkles, Truck, Workflow } from 'lucide-react'
import { awake, checkHealth, serverWaking } from './api'
import { Account, type Session } from './Account'
import { GenieMascot } from './components/GenieMascot'
import { Shop } from './Shop'
import { clearStoredMemoryPreference } from './components/PreferenceMemory'
import './styles.css'

function initialTheme() {
  try {
    const saved = localStorage.getItem('theme')
    if (saved === 'light' || saved === 'dark') return saved
  } catch {
    // Private browsing may block storage.
  }
  return 'system'
}

function Theme() {
  const [theme, setTheme] = useState(initialTheme)
  useEffect(() => {
    document.documentElement.dataset.theme = theme
    try {
      localStorage.setItem('theme', theme)
    } catch {
      // Keep the current session usable.
    }
  }, [theme])
  return (
    <label className="theme-control">
      <span className="theme-label">Theme</span>
      <select value={theme} onChange={e => setTheme(e.target.value)}>
        <option value="system">System</option>
        <option value="light">Light</option>
        <option value="dark">Dark</option>
      </select>
    </label>
  )
}

function Health() {
  const [status, setStatus] = useState('Connecting…')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      controller.abort()
      setStatus('Service unavailable')
    }, 90000)
    checkHealth(controller.signal).then(() => {
      if (!controller.signal.aborted) setStatus('Service online')
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('Service unavailable')
    }).finally(() => clearTimeout(timer))
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [attempt])
  const online = status === 'Service online'
  return (
    <div className="health">
      <span className={`health-dot ${online ? 'is-online' : status.startsWith('Connecting') ? 'is-checking' : ''}`} aria-hidden="true" />
      <span role="status">{status}</span>
      {status === 'Service unavailable' && (
        <button
          type="button"
          className="btn-soft btn-compact"
          onClick={() => {
            setStatus('Connecting…')
            setAttempt(n => n + 1)
          }}
        >
          Retry
        </button>
      )}
    </div>
  )
}

/** Tells a returning customer why the next step takes a moment, and starts waking at once. */
function WakeNotice() {
  const waking = useSyncExternalStore(serverWaking.subscribe, serverWaking.current)
  useEffect(() => {
    const back = () => { if (!document.hidden) void awake() }
    document.addEventListener('visibilitychange', back)
    return () => document.removeEventListener('visibilitychange', back)
  }, [])
  return (
    <div className="wake-notice" aria-live="polite">
      {waking && <p className="inline-wait"><span className="loader" aria-hidden="true" />Waking the server after a quiet spell. This can take up to a minute. Your request will continue by itself.</p>}
    </div>
  )
}

function Home() {
  const [session, setSession] = useState<Session>()
  const [authNotice, setAuthNotice] = useState('')
  const [signingOut, setSigningOut] = useState(false)

  useEffect(() => {
    if (!session) return
    session.token.onExpiry = () => {
      clearStoredMemoryPreference()
      setSession(undefined)
      setAuthNotice('You were signed out to protect your account. Sign in again to continue.')
    }
    return () => { session.token.onExpiry = undefined }
  }, [session])

  useEffect(() => {
    document.documentElement.dataset.signedIn = session ? 'true' : 'false'
    return () => {
      delete document.documentElement.dataset.signedIn
    }
  }, [session])

  if (session) {
    return (
      <Shop
        session={session}
        accountPanel={
          <Account
            key="form"
            session={session}
            setSession={setSession}
            notice={authNotice}
            onNotice={setAuthNotice}
            signingOut={signingOut}
            onSigningOut={setSigningOut}
          />
        }
      />
    )
  }

  return (
    <div className={`welcome-layout ${window.location.hash.startsWith('#group=') ? 'is-invited' : ''}`}>
      <section className="welcome-hero">
        <span className="welcome-eyebrow">
          <Sparkles aria-hidden size={13} />
          <span>India AI Open 2026 · Simulated ordering</span>
        </span>
        <div className="welcome-title">
          <GenieMascot size={82} mood="happy" framed />
          <div>
            <h1>Meet Genie</h1>
            <p className="welcome-tagline">You crave. Genie takes care.</p>
          </div>
        </div>
        <p className="welcome-copy">
          Tell Genie what you’re craving, in English, Hindi or Hinglish. It finds dishes that fit your diet, allergies and budget. Orders are simulated, so nothing is charged.
        </p>
      </section>

      <section key="account" className="panel welcome-auth">
        <Account
          key="form"
          setSession={setSession}
          notice={authNotice}
          onNotice={setAuthNotice}
          signingOut={signingOut}
          onSigningOut={setSigningOut}
        />
      </section>

      <ul className="welcome-pillars" aria-label="What to expect">
        <li>
          <ShieldCheck aria-hidden size={16} />
          <div>
            <strong>Nothing is ordered without you</strong>
            <span>You approve every simulated order, and twice above ₹2,000.</span>
          </div>
        </li>
        <li>
          <Workflow aria-hidden size={16} />
          <div>
            <strong>See how Genie works</strong>
            <span>Follow each step Genie takes, live.</span>
          </div>
        </li>
        <li>
          <Truck aria-hidden size={16} />
          <div>
            <strong>Track it live</strong>
            <span>Watch your simulated order from kitchen to door. We never invent a location.</span>
          </div>
        </li>
      </ul>
    </div>
  )
}

const moved = 'twiggy:moved'
function watchPath(changed: () => void) {
  window.addEventListener('popstate', changed)
  window.addEventListener(moved, changed)
  return () => { window.removeEventListener('popstate', changed); window.removeEventListener(moved, changed) }
}

/** Goes home without loading the page again, which would sign the customer out. */
function HomeLink({ className, children }: { className: string; children: ReactNode }) {
  function go(event: MouseEvent) {
    if (event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
    event.preventDefault()
    window.history.pushState(null, '', '/')
    window.dispatchEvent(new Event(moved))
  }
  return <a href="/" className={className} onClick={go}>{children}</a>
}

function App() {
  const path = useSyncExternalStore(watchPath, () => window.location.pathname)
  return (
    <div className="app-shell">
      <a className="skip" href="#main">Skip to content</a>
      <WakeNotice />
      <header className="site-header">
        <HomeLink className="brand-link">
          <span className="brand-mark" aria-hidden="true">
            <GenieMascot size={28} />
          </span>
          <span className="brand-stack">
            <span className="brand-wordmark">
              Twiggy <em className="brand-accent">Genie</em>
            </span>
            <span className="brand-tagline">You crave. Genie takes care.</span>
          </span>
        </HomeLink>
        <div className="header-right">
          <span className="header-sim-pill">Simulation</span>
          <Theme />
        </div>
      </header>
      <main tabIndex={-1} id="main">
        {path === '/' ? <Home /> : (
          <section className="panel welcome-fallback">
            <h1>Page unavailable</h1>
            <HomeLink className="btn-primary">Home</HomeLink>
          </section>
        )}
      </main>
      <footer className="site-footer">
        <Health />
        <p className="footer-note">Twiggy Genie · You crave. Genie takes care. · Simulated ordering only</p>
      </footer>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><App /></StrictMode>,
)
