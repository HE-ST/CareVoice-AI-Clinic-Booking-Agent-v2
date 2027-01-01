import { useState, type SyntheticEvent } from 'react'
import { Plus, X } from 'lucide-react'
import { api, dayKey, formatDate, messageOf, type Doctor, type Schedule, type Sitting } from './api'
import { ErrorNote } from './ui'

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const DEFAULT = { opens: '09:00', closes: '17:00' }

type Done = (message: string) => void
type Week = { opens: string; closes: string }[][]
const toWeek = (hours: Sitting[]): Week =>
  WEEKDAYS.map((_, i) => hours.filter((h) => h.weekday === i + 1).map(({ opens, closes }) => ({ opens, closes })))

function DoctorHours({ doctor, hours, onDone }: { doctor: Doctor; hours: Sitting[]; onDone: Done }) {
  const [week, setWeek] = useState(() => toWeek(hours))
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const changed = JSON.stringify(week) !== JSON.stringify(toWeek(hours))
  const firstOpen = week.findIndex((day) => day.length > 0)

  const setDay = (day: number, sittings: Week[number]) => setWeek(week.map((d, i) => (i === day ? sittings : d)))
  const setTime = (day: number, index: number, part: Partial<typeof DEFAULT>) =>
    setDay(day, week[day].map((s, i) => (i === index ? { ...s, ...part } : s)))

  const save = async (e: SyntheticEvent) => {
    e.preventDefault()
    setBusy(true)
    setError('')
    try {
      await api.saveHours(doctor.id, week.flatMap((day, i) => day.map((s) => ({ weekday: i + 1, ...s }))))
      onDone(`Saved ${doctor.name}'s hours.`)
    } catch (problem) { setError(messageOf(problem)) }
    setBusy(false)
  }

  return (
    <form className="panel" onSubmit={save}>
      <h2>{doctor.name}</h2>
      <p className="muted">{doctor.specialty ?? 'Doctor'}, {doctor.minutes} minutes per appointment</p>
      <ul className="week">
        {week.map((day, i) => (
          <li key={WEEKDAYS[i]}>
            <label className="check">
              <input type="checkbox" checked={day.length > 0} onChange={(e) => setDay(i, e.target.checked ? (week[firstOpen] ?? [DEFAULT]) : [])} />
              {WEEKDAYS[i]}
            </label>
            <div className="sittings">
              {day.length === 0 && <span className="muted">Closed</span>}
              {day.map((s, n) => (
                <span className="sitting" key={n}>
                  <input type="time" required aria-label={`${WEEKDAYS[i]} opens`} value={s.opens} onChange={(e) => setTime(i, n, { opens: e.target.value })} />
                  to
                  <input type="time" required aria-label={`${WEEKDAYS[i]} closes`} value={s.closes} onChange={(e) => setTime(i, n, { closes: e.target.value })} />
                  {day.length > 1 && (
                    <button type="button" className="icon-button" aria-label={`Remove ${s.opens} to ${s.closes} on ${WEEKDAYS[i]}`} onClick={() => setDay(i, day.filter((_, x) => x !== n))}><X size={18} /></button>
                  )}
                </span>
              ))}
              {day.length > 0 && day.length < 4 && (
                <button type="button" className="icon-button" title="Add another time" aria-label={`Add another time on ${WEEKDAYS[i]}`} onClick={() => setDay(i, [...day, { opens: '', closes: '' }])}><Plus size={18} /></button>
              )}
            </div>
          </li>
        ))}
      </ul>
      <ErrorNote>{error}</ErrorNote>
      <footer className="dialog-foot">
        {firstOpen >= 0
          ? <button type="button" className="link" onClick={() => setWeek(week.map((d) => (d.length ? week[firstOpen] : d)))}>Copy {WEEKDAYS[firstOpen]} to other open days</button>
          : <p className="muted">No open days, so nobody can book.</p>}
        <button className="button primary" disabled={!changed || busy}>{busy ? 'Saving…' : 'Save hours'}</button>
      </footer>
    </form>
  )
}

const asDate = (day: string) => formatDate(`${day}T12:00:00+05:30`)

function TimeOff({ doctors, schedule, onDone }: { doctors: Doctor[]; schedule: Schedule; onDone: Done }) {
  const today = dayKey(new Date())
  const [doctorId, setDoctorId] = useState('')
  const [first, setFirst] = useState('')
  const [last, setLast] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async (work: () => Promise<unknown>, message: string) => {
    setBusy(true)
    setError('')
    try { await work(); onDone(message); setFirst(''); setLast('') } catch (e) { setError(messageOf(e)) }
    setBusy(false)
  }
  const nameOf = (id: number) => doctors.find((d) => d.id === id)?.name ?? 'Inactive doctor'
  return (
    <section className="panel">
      <h2>Time off</h2>
      <form className="leave-form" onSubmit={(e) => { e.preventDefault(); run(() => api.addLeave(doctorId ? Number(doctorId) : null, first, last || first), 'Time off added.') }}>
        <div className="field">
          <label htmlFor="leave-doctor">Doctor</label>
          <select id="leave-doctor" value={doctorId} onChange={(e) => setDoctorId(e.target.value)}>
            <option value="">All doctors</option>
            {doctors.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select>
        </div>
        <div className="field"><label htmlFor="leave-first">First day</label><input id="leave-first" type="date" required min={today} value={first} onChange={(e) => setFirst(e.target.value)} /></div>
        <div className="field"><label htmlFor="leave-last">Last day</label><input id="leave-last" type="date" min={first || today} value={last || first} onChange={(e) => setLast(e.target.value)} /></div>
        <button className="button primary" disabled={busy}>Add time off</button>
      </form>
      <ErrorNote>{error}</ErrorNote>
      {schedule.leave.length === 0 ? <p className="muted">No time off is planned.</p> : (
        <ul className="leave-list">
          {schedule.leave.map((l) => (
            <li key={l.id}>
              <span><b>{asDate(l.first)}{l.last !== l.first && ` to ${asDate(l.last)}`}</b><small>{nameOf(l.doctorId)}</small></span>
              <button type="button" className="link red" disabled={busy} aria-label={`Remove time off for ${nameOf(l.doctorId)} on ${asDate(l.first)}`} onClick={() => run(() => api.removeLeave(l.id), 'Time off removed.')}>Remove</button>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

export default function Timing({ doctors, schedule, onDone }: { doctors: Doctor[]; schedule: Schedule; onDone: Done }) {
  return (
    <>
      <div className="page-head"><h1>Timing</h1></div>
      <TimeOff doctors={doctors} schedule={schedule} onDone={onDone} />
      {doctors.map((d) => {
        const hours = schedule.hours.filter((h) => h.doctorId === d.id)
        // A new key reloads the form once saved hours come back.
        return <DoctorHours key={`${d.id}-${JSON.stringify(hours)}`} doctor={d} hours={hours} onDone={onDone} />
      })}
    </>
  )
}
