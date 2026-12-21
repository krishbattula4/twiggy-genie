import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, Link, Route, Routes } from 'react-router'
import { MessagesSquare, ShoppingBag, Sparkles, Workflow } from 'lucide-react'
import { checkHealth } from './api'
import { Account, type Session } from './Account'
import { Shop } from './Shop'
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
  return <label>Theme <select value={theme} onChange={e => setTheme(e.target.value)}>
    <option value="system">System</option>
    <option value="light">Light</option>
    <option value="dark">Dark</option>
  </select></label>
}

function Health() {
  const [status, setStatus] = useState('Checking API…')
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      controller.abort()
      setStatus('API unavailable')
    }, 5000)
    checkHealth(controller.signal).then(() => {
      if (!controller.signal.aborted) setStatus('API online')
    }).catch(() => {
      if (!controller.signal.aborted) setStatus('API unavailable')
    }).finally(() => clearTimeout(timer))
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [attempt])
  return <div className="health">
    <span role="status">{status}</span>
    {status === 'API unavailable' && <button onClick={() => {
      setStatus('Checking API…')
      setAttempt(n => n + 1)
    }}>Retry</button>}
  </div>
}

function Home() {
  const [session, setSession] = useState<Session>()
  if (session) return <div className="shopping">
    <Shop key={session.profile.version} session={session} />
    <section key="account"><Account key="form" session={session} setSession={setSession} /></section>
  </div>
  return <div className="layout grid gap-5">
    <nav aria-label="Conversations">
      <h2><MessagesSquare aria-hidden /> History</h2>
      <p>No conversations yet.</p>
    </nav>
    <section key="account" className="welcome">
      <Sparkles aria-hidden size={44} />
      <h1>Meet Genie</h1>
      <p>Sign in to browse menus and preview a simulated order. Genie is in development.</p>
      <Account key="form" setSession={setSession} />
    </section>
    <aside aria-label="Order details">
      <h2><ShoppingBag aria-hidden /> Cart</h2>
      <p>Your cart is empty.</p>
      <hr />
      <h2><Workflow aria-hidden /> Tool activity</h2>
      <p>No tools have run.</p>
    </aside>
  </div>
}

function App() {
  return <>
    <a className="skip" href="#main">Skip to content</a>
    <header className="flex flex-wrap items-center justify-between gap-4">
      <Link to="/">Twiggy <span>+ Genie</span></Link>
      <Theme />
    </header>
    <main tabIndex={-1} id="main">
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="*" element={<section><h1>Page unavailable</h1><Link to="/">Home</Link></section>} />
      </Routes>
    </main>
    <footer><Health /></footer>
  </>
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>,
)
