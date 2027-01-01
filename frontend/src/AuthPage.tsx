import { useState, type SyntheticEvent } from 'react'
import { Stethoscope, UserRound } from 'lucide-react'
import { api, ApiError, messageOf, type User } from './api'
import { ErrorNote, Field, Logo, PhoneField } from './ui'

type Mode = 'login' | 'signup' | 'code'
const WAVE = [18, 34, 58, 92, 70, 120, 168, 132, 196, 150, 104, 142, 88, 60, 96, 52, 30, 16]

function Scene() {
  return (
    <svg className="scene" viewBox="0 0 440 340" role="img" aria-label="A voice call turning into a booked appointment">
      <circle cx="330" cy="120" r="190" fill="#1b2b28" />
      <circle cx="330" cy="120" r="120" fill="#243a35" />
      {WAVE.map((h, i) => (
        <rect key={i} x={14 + i * 23} y={140 - h / 2} width="12" height={h} rx="6" fill={i < 9 ? '#ff8a6b' : '#79dcc0'} />
      ))}
      <g transform="rotate(-4 250 260)">
        <rect x="126" y="196" width="284" height="116" rx="16" fill="#070d0c" opacity=".6" />
        <rect x="118" y="186" width="284" height="116" rx="16" fill="#eaf3f0" />
        <rect x="118" y="186" width="76" height="116" rx="16" fill="#ffd9cd" />
        <rect x="176" y="186" width="18" height="116" fill="#ffd9cd" />
        <text x="156" y="236" textAnchor="middle" className="scene-small">Mon</text>
        <text x="156" y="272" textAnchor="middle" className="scene-big">10</text>
        <text x="212" y="230" className="scene-title">Appointment booked</text>
        <text x="212" y="254" className="scene-small">General physician</text>
        <text x="212" y="278" className="scene-small">10:00 am, 15 minutes</text>
      </g>
    </svg>
  )
}

function useSubmit(onUser: (user: User) => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const submit = async (action: () => Promise<User>, onError?: (e: unknown) => void) => {
    setBusy(true)
    setError('')
    try {
      onUser(await action())
    } catch (e) {
      setError(messageOf(e))
      onError?.(e)
      setBusy(false)
    }
  }
  return { busy, error, setError, submit }
}

function PatientForm({ onUser }: { onUser: (user: User) => void }) {
  const [mode, setMode] = useState<Mode>('login')
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [known, setKnown] = useState(false)
  const { busy, error, setError, submit } = useSubmit(onUser)

  const show = (next: Mode) => { setMode(next); setError(''); setPassword(''); setKnown(false) }
  const onSubmit = (e: SyntheticEvent) => {
    e.preventDefault()
    void submit(
      () => mode === 'login' ? api.patientLogin(phone, password)
        : mode === 'signup' ? api.patientSignup(name, phone, password)
        : api.patientRedeem(phone, code, password),
      (problem) => setKnown(problem instanceof ApiError && problem.status === 409),
    )
  }

  return (
    <form onSubmit={onSubmit}>
      <h1>{{ login: 'Welcome back', signup: 'Create your account', code: 'Use your clinic code' }[mode]}</h1>
      {mode === 'code' && <p className="muted">Reception can give you a code if you have visited before or forgot your password.</p>}
      {mode === 'signup' && <Field id="name" label="Full name" autoComplete="name" required minLength={2} maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />}
      <PhoneField id="phone" value={phone} onChange={setPhone} />
      {mode === 'code' && <Field id="code" label="Clinic code" autoComplete="one-time-code" autoCapitalize="characters" required maxLength={12} value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} />}
      <Field
        key={mode} id="password" type="password" required maxLength={200}
        label={mode === 'code' ? 'New password' : 'Password'}
        autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
        minLength={mode === 'login' ? undefined : 8}
        hint={mode === 'login' ? undefined : 'At least 8 characters'}
        value={password} onChange={(e) => setPassword(e.target.value)}
      />
      <ErrorNote>{error}</ErrorNote>
      {known && <button type="button" className="button quiet wide" onClick={() => show('code')}>I have a code from reception</button>}
      <button className="button primary wide" disabled={busy}>
        {busy ? 'Please wait…' : { login: 'Log in', signup: 'Create account', code: 'Set password and log in' }[mode]}
      </button>
      <div className="form-links">
        {mode === 'login'
          ? <>
              <button type="button" className="link" onClick={() => show('signup')}>New here? Create an account</button>
              <button type="button" className="link" onClick={() => show('code')}>Forgot password, or have a clinic code?</button>
            </>
          : <button type="button" className="link" onClick={() => show('login')}>Back to log in</button>}
      </div>
    </form>
  )
}

function StaffForm({ onUser }: { onUser: (user: User) => void }) {
  const [password, setPassword] = useState('')
  const { busy, error, submit } = useSubmit(onUser)
  return (
    <form onSubmit={(e) => { e.preventDefault(); void submit(() => api.staffLogin(password)) }}>
      <h1>Staff login</h1>
      <p className="muted">Use the shared clinic password.</p>
      <Field id="staff-password" label="Clinic password" type="password" autoComplete="current-password" required maxLength={200} value={password} onChange={(e) => setPassword(e.target.value)} />
      <ErrorNote>{error}</ErrorNote>
      <button className="button primary wide" disabled={busy}>{busy ? 'Please wait…' : 'Log in'}</button>
    </form>
  )
}

export default function AuthPage({ onUser, notice }: { onUser: (user: User) => void; notice: string }) {
  const [who, setWho] = useState<'patient' | 'staff'>('patient')
  return (
    <div className="auth">
      <aside className="auth-side">
        <Logo />
        <Scene />
        <p>Book a doctor by talking to our receptionist, or pick a time yourself.</p>
      </aside>
      <main className="auth-main">
        <div className="auth-box">
          {notice && <p className="notice" role="status">{notice}</p>}
          <div className="roles" role="group" aria-label="Who is logging in">
            <button type="button" aria-pressed={who === 'patient'} onClick={() => setWho('patient')}><UserRound size={26} aria-hidden />Patient</button>
            <button type="button" aria-pressed={who === 'staff'} onClick={() => setWho('staff')}><Stethoscope size={26} aria-hidden />Clinic staff</button>
          </div>
          {who === 'patient' ? <PatientForm onUser={onUser} /> : <StaffForm onUser={onUser} />}
        </div>
      </main>
    </div>
  )
}
