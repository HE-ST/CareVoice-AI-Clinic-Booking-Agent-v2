import { useEffect, useState, type SyntheticEvent } from 'react'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { addDays, api, dayKey, formatLongDay, formatTime, messageOf, type Appointment, type DaySlots, type Doctor } from './api'
import { Dialog, ErrorNote, Field, PhoneField } from './ui'

const DAYS_SHOWN = 7
const dayPart = (day: string, options: Intl.DateTimeFormatOptions) =>
  new Date(`${day}T12:00:00Z`).toLocaleDateString('en-IN', { timeZone: 'UTC', ...options })

const PARTS = [['Morning', 0, 12], ['Afternoon', 12, 17], ['Evening', 17, 24]] as const
const hourOf = (start: string) => Number(start.slice(11, 13))

function Slots({ day, value, onChange }: { day: DaySlots; value: string; onChange: (start: string) => void }) {
  if (day.closed) return <p className="muted slots-note">{day.closed === 'leave' ? 'The doctor is on leave this day.' : 'The doctor does not work this day.'} Try another day.</p>
  if (day.free.length === 0) return <p className="muted slots-note">No free times are left on this day. Try another day.</p>
  return (
    <div className="slot-list">
      {PARTS.map(([name, from, to]) => {
        const free = day.free.filter((s) => hourOf(s) >= from && hourOf(s) < to)
        return free.length > 0 && (
          <div key={name} role="group" aria-label={name}>
            <p className="muted">{name}</p>
            <div className="slots">
              {free.map((s) => <button key={s} type="button" className="choice" aria-pressed={s === value} onClick={() => onChange(s)}>{formatTime(s)}</button>)}
            </div>
          </div>
        )
      })}
    </div>
  )
}

/** Books a new appointment, or moves `moving` to another time. */
export default function BookingDialog({ doctors, moving, patient, askPatient = false, onSubmit, onClose }: {
  doctors: Doctor[]
  moving?: Appointment
  patient?: { name: string; phone: string }
  askPatient?: boolean
  onSubmit: (choice: { doctor: Doctor; start: string; name: string; phone: string }) => Promise<void>
  onClose: () => void
}) {
  const [today] = useState(() => dayKey(new Date()))
  const [doctorId, setDoctorId] = useState(moving?.doctorId ?? doctors[0]?.id)
  const [firstDay, setFirstDay] = useState(today)
  const [picked, setPicked] = useState('')
  const [loaded, setLoaded] = useState<{ key: string; week: DaySlots[] }>()
  const [attempt, setAttempt] = useState(0)
  const [start, setStart] = useState('')
  const [name, setName] = useState(patient?.name ?? '')
  const [phone, setPhone] = useState(patient?.phone ?? '')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const doctor = doctors.find((d) => d.id === doctorId)
  const days = Array.from({ length: DAYS_SHOWN }, (_, i) => addDays(firstDay, i))

  const key = `${doctorId} ${firstDay} ${attempt}`
  const week = loaded?.key === key ? loaded.week : undefined
  // Until a day is picked, show the first one with a free time.
  const day = picked || week?.find((d) => d.free.length > 0)?.day
  const shown = week?.find((d) => d.day === day)
  const movingId = moving?.id

  useEffect(() => {
    if (!doctorId) return
    let current = true
    api.slots(doctorId, firstDay, DAYS_SHOWN, movingId)
      .then((w) => { if (current) setLoaded({ key, week: w }) })
      .catch((e) => { if (current) setError(messageOf(e)) })
    return () => { current = false }
  }, [doctorId, firstDay, movingId, key])

  const pickDay = (next: string) => { setPicked(next); setStart('') }
  const page = (n: number) => { setFirstDay(addDays(firstDay, n)); pickDay('') }

  const submit = async (e: SyntheticEvent) => {
    e.preventDefault()
    if (!doctor || !start) return
    setBusy(true)
    setError('')
    try {
      await onSubmit({ doctor, start, name: name.trim(), phone })
    } catch (problem) {
      setError(messageOf(problem))
      setBusy(false)
      // Someone may have just taken this time, so fetch the free ones again.
      setStart('')
      setAttempt(attempt + 1)
    }
  }

  return (
    <Dialog title={moving ? 'Move appointment' : 'Book an appointment'} className="booking" onClose={onClose}>
      <form onSubmit={submit}>
        {moving ? (
          <p className="moving">{moving.doctor}, now on <b>{formatLongDay(moving.start)} at {formatTime(moving.start)}</b></p>
        ) : (
          <fieldset>
            <legend>Doctor</legend>
            {doctors.length === 0 && <p className="muted">No doctors are available right now.</p>}
            <div className="doctors">
              {doctors.map((d) => (
                <button key={d.id} type="button" className="choice doctor" aria-pressed={d.id === doctorId} onClick={() => { setDoctorId(d.id); pickDay('') }}>
                  <b>{d.name}</b><span>{d.specialty ?? 'Doctor'}, {d.minutes} min</span>
                </button>
              ))}
            </div>
            {doctor && <p className="muted hours-note">{doctor.hours}</p>}
          </fieldset>
        )}
        <fieldset>
          <legend>Day</legend>
          <div className="day-row">
            <button type="button" className="icon-button" aria-label="Earlier days" disabled={firstDay <= today} onClick={() => page(-DAYS_SHOWN)}><ChevronLeft size={20} /></button>
            <div className="days">
              {days.map((d) => (
                <button key={d} type="button" className="choice day" disabled={week?.find((w) => w.day === d)?.free.length === 0} aria-pressed={d === day} aria-label={dayPart(d, { weekday: 'long', day: 'numeric', month: 'long' })} onClick={() => pickDay(d)}>
                  <span>{dayPart(d, { weekday: 'short' })}</span><b>{dayPart(d, { day: 'numeric' })}</b><span>{dayPart(d, { month: 'short' })}</span>
                </button>
              ))}
            </div>
            <button type="button" className="icon-button" aria-label="Later days" onClick={() => page(DAYS_SHOWN)}><ChevronRight size={20} /></button>
          </div>
        </fieldset>
        <fieldset>
          <legend>Time</legend>
          {!week && !error && <p className="muted slots-note">Checking free times…</p>}
          {week && !shown && <p className="muted slots-note">No free times this week. Try the next one.</p>}
          {shown && <Slots day={shown} value={start} onChange={setStart} />}
        </fieldset>
        {askPatient && !moving && (
          <fieldset className="two">
            <legend>Patient</legend>
            <Field id="patient-name" label="Full name" required maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
            <PhoneField id="patient-phone" value={phone} onChange={setPhone} />
          </fieldset>
        )}
        <ErrorNote>{error}</ErrorNote>
        <footer className="dialog-foot">
          <p>{start && doctor ? <><b>{formatLongDay(start)}, {formatTime(start)}</b><br />{doctor.name}</> : 'Pick a time to continue'}</p>
          <button className="button primary" disabled={!start || busy}>{busy ? 'Saving…' : moving ? 'Move appointment' : 'Confirm booking'}</button>
        </footer>
      </form>
    </Dialog>
  )
}
