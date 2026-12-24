import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { ShieldCheck, Sparkles, Truck, Workflow } from 'lucide-react'
import { checkHealth } from './api'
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
  const [status, setStatus] = useState('Checking API process…')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      controller.abort()
      setStatus('API process unavailable')
    }, 90000)
    checkHealth(controller.signal).then(() => {
      if (!controller.signal.aborted) setStatus('API process online')
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('API process unavailable')
    }).finally(() => clearTimeout(timer))
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [attempt])
  const online = status === 'API process online'
  return (
    <div className="health" title="Process liveness. Database readiness is checked before sign-in or registration.">
      <span className={`health-dot ${online ? 'is-online' : status.startsWith('Checking') ? 'is-checking' : ''}`} aria-hidden="true" />
      <span role="status">{status}</span>
      {status === 'API process unavailable' && (
        <button
          type="button"
          className="btn-soft btn-compact"
          onClick={() => {
            setStatus('Checking API process…')
            setAttempt(n => n + 1)
          }}
        >
          Retry
        </button>
      )}
    </div>
  )
}

function Home() {
  const [session, setSession] = useState<Session>()
  const [addressRefresh, setAddressRefresh] = useState(0)
  const [authNotice, setAuthNotice] = useState('')
  const [signingOut, setSigningOut] = useState(false)

  useEffect(() => {
    if (!session) return
    session.token.onExpiry = () => {
      clearStoredMemoryPreference()
      setSession(undefined)
      setAuthNotice('Your session ended. Sign in again to resume tracking.')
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
        addressRefresh={addressRefresh}
        onAddressChange={() => setAddressRefresh(n => n + 1)}
        accountPanel={
          <Account
            key="form"
            session={session}
            setSession={setSession}
            addressRefresh={addressRefresh}
            onAddressChange={() => setAddressRefresh(n => n + 1)}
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
          Your warm, safety-first food concierge. Browse real menus, check listed allergens and review simulated orders with explicit approval.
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
            <span>Follow each tool Genie uses, live, without exposing private details.</span>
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

function App() {
  return (
    <div className="app-shell">
      <a className="skip" href="#main">Skip to content</a>
      <header className="site-header">
        <Link to="/" className="brand-link">
          <span className="brand-mark" aria-hidden="true">
            <GenieMascot size={28} />
          </span>
          <span className="brand-stack">
            <span className="brand-wordmark">
              Twiggy <em className="brand-accent">Genie</em>
            </span>
            <span className="brand-tagline">You crave. Genie takes care.</span>
          </span>
        </Link>
        <div className="header-right">
          <span className="header-sim-pill">Simulation</span>
          <Theme />
        </div>
      </header>
      <main tabIndex={-1} id="main">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route
            path="*"
            element={
              <section className="panel welcome-fallback">
                <h1>Page unavailable</h1>
                <Link to="/" className="btn-primary">Home</Link>
              </section>
            }
          />
        </Routes>
      </main>
      <footer className="site-footer">
        <Health />
        <p className="footer-note">Twiggy Genie · You crave. Genie takes care. · Simulated ordering only</p>
      </footer>
    </div>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>,
)
