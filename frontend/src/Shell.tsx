import type { ReactNode } from 'react'
import { LogOut, Phone, type LucideIcon } from 'lucide-react'
import { Logo } from './ui'

export interface NavItem { name: string; icon: LucideIcon; active: boolean; onClick: () => void }

/** Side menu on wide screens; top bar and bottom tabs on phones. */
export default function Shell({ who, nav = [], onLogout, children }: { who: string; nav?: NavItem[]; onLogout: () => void; children: ReactNode }) {
  return (
    <div className={nav.length ? 'app has-tabs' : 'app'}>
      <header className="side">
        <Logo />
        {nav.length > 0 && (
          <nav aria-label="Pages">
            {nav.map(({ name, icon: Icon, active, onClick }) => (
              <button key={name} type="button" aria-current={active ? 'page' : undefined} onClick={onClick}><Icon size={20} aria-hidden />{name}</button>
            ))}
          </nav>
        )}
        <div className="account">
          <p>{who}</p>
          <button type="button" className="icon-button" aria-label="Log out" title="Log out" onClick={onLogout}><LogOut size={20} /></button>
        </div>
      </header>
      <main>{children}</main>
    </div>
  )
}

const BARS = [22, 40, 64, 34, 80, 52, 96, 70, 44, 88, 60, 30, 74, 46, 24]
export function CallCard({ text, onCall }: { text: string; onCall: () => void }) {
  return (
    <section className="call-card">
      <div className="call-card-wave" aria-hidden>{BARS.map((h, i) => <i key={i} style={{ height: `${h}%` }} />)}</div>
      <div>
        <h2>Talk to the receptionist</h2>
        <p>{text}</p>
      </div>
      <button type="button" className="button call-button" onClick={onCall}><Phone size={20} />Start call</button>
    </section>
  )
}
