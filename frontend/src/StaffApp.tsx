import { useCallback, useEffect, useMemo, useState } from 'react'
import { CalendarDays, CalendarPlus, Clock, LayoutGrid, Search, Users } from 'lucide-react'
import {
  api, byStart, dayKey, formatDate, formatDay, formatLongDay, formatTime, isUpcoming, messageOf,
  type Appointment, type Doctor, type Patient, type Schedule,
} from './api'
import BookingDialog from './BookingDialog'
import CallDialog from './CallDialog'
import CancelDialog from './CancelDialog'
import Shell, { CallCard } from './Shell'
import Timing from './Timing'
import { useCall } from './useCall'
import { Dialog, ErrorNote, Status } from './ui'

const PAGES = ['Dashboard', 'Appointments', 'Patients', 'Timing'] as const
type Page = (typeof PAGES)[number]
const ICONS = { Dashboard: LayoutGrid, Appointments: CalendarDays, Patients: Users, Timing: Clock }
type Open =
  | { kind: 'book'; patient?: { name: string; phone: string } }
  | { kind: 'move'; appointment: Appointment }
  | { kind: 'cancel'; appointment: Appointment }
  | { kind: 'code'; patient: Patient }
type Act = (open: Open) => void

function AppointmentTable({ rows, act, empty }: { rows: Appointment[]; act: Act; empty: string }) {
  if (rows.length === 0) return <p className="empty">{empty}</p>
  return (
    <table className="stack">
      <thead><tr><th>When</th><th>Patient</th><th>Doctor</th><th>Status</th><th><span className="sr">Actions</span></th></tr></thead>
      <tbody>
        {rows.map((a) => (
          <tr key={a.id}>
            <td data-label="When"><b>{formatTime(a.start)}</b><small>{formatDay(a.start)}</small></td>
            <td data-label="Patient">{a.patientName}<small>{a.patientPhone}</small></td>
            <td data-label="Doctor">{a.doctor}<small>{a.specialty}</small></td>
            <td data-label="Status"><Status appointment={a} /></td>
            <td className="row-actions">
              {isUpcoming(a) && <>
                <button type="button" className="link" onClick={() => act({ kind: 'move', appointment: a })}>Move</button>
                <button type="button" className="link red" onClick={() => act({ kind: 'cancel', appointment: a })}>Cancel</button>
              </>}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function SearchBox({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  return (
    <div className="search">
      <Search size={18} aria-hidden />
      <input id={id} type="search" aria-label="Search by name or phone" placeholder="Search name or phone" value={value} onChange={(e) => onChange(e.target.value)} />
    </div>
  )
}

function Conflicts({ appointments, schedule, act }: { appointments: Appointment[]; schedule: Schedule; act: Act }) {
  const rows = appointments.filter((a) => isUpcoming(a) && schedule.conflicts.includes(a.id)).sort(byStart)
  if (rows.length === 0) return null
  return (
    <section className="panel warn">
      <h2>{rows.length === 1 ? '1 booking is' : `${rows.length} bookings are`} outside working hours</h2>
      <p className="muted">The doctor is off at these times. Call the patient, then move or cancel the booking.</p>
      <AppointmentTable rows={rows} act={act} empty="" />
    </section>
  )
}

function Dashboard({ appointments, doctors, schedule, act, onCall }: { appointments: Appointment[]; doctors: Doctor[]; schedule: Schedule; act: Act; onCall: () => void }) {
  const today = dayKey(new Date())
  const upcoming = appointments.filter(isUpcoming).sort(byStart)
  const todayCount = appointments.filter((a) => a.status === 'confirmed' && dayKey(a.start) === today).length
  const stats = [
    ['Upcoming', upcoming.length],
    ['Confirmed', appointments.filter((a) => a.status === 'confirmed').length],
    ['Cancelled', appointments.filter((a) => a.status === 'cancelled').length],
    ['All bookings', appointments.length],
    ['Doctors', doctors.length],
  ] as const
  return (
    <>
      <div className="page-head">
        <div>
          <p className="muted">{formatLongDay(new Date())}</p>
          <h1>{todayCount === 0 ? 'No appointments today' : `${todayCount} appointment${todayCount === 1 ? '' : 's'} today`}</h1>
        </div>
        <button type="button" className="button primary" onClick={() => act({ kind: 'book' })}><CalendarPlus size={20} />Book appointment</button>
      </div>
      <dl className="stats">
        {stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
      <Conflicts appointments={appointments} schedule={schedule} act={act} />
      <CallCard text="Find, book, move or cancel an appointment for a patient by voice." onCall={onCall} />
      <section className="panel">
        <h2>Coming up</h2>
        <AppointmentTable rows={upcoming.slice(0, 8)} act={act} empty="Nothing is booked yet. New bookings will show here." />
      </section>
    </>
  )
}

const FILTERS = ['Upcoming', 'Past', 'Cancelled', 'All'] as const
function Appointments({ appointments, act }: { appointments: Appointment[]; act: Act }) {
  const [filter, setFilter] = useState<(typeof FILTERS)[number]>('Upcoming')
  const [search, setSearch] = useState('')
  const rows = useMemo(() => {
    const wanted = search.trim().toLowerCase()
    const kept = appointments.filter((a) =>
      (filter === 'All'
        || (filter === 'Upcoming' && isUpcoming(a))
        || (filter === 'Cancelled' && a.status === 'cancelled')
        || (filter === 'Past' && a.status !== 'cancelled' && !isUpcoming(a)))
      && `${a.patientName} ${a.patientPhone} ${a.doctor}`.toLowerCase().includes(wanted))
    return filter === 'Upcoming' ? kept.sort(byStart) : kept
  }, [appointments, filter, search])
  return (
    <section>
      <div className="page-head">
        <h1>Appointments</h1>
        <button type="button" className="button primary" onClick={() => act({ kind: 'book' })}><CalendarPlus size={18} />Book appointment</button>
      </div>
      <div className="tools">
        <div className="switch" role="group" aria-label="Show">
          {FILTERS.map((f) => <button key={f} type="button" aria-pressed={f === filter} onClick={() => setFilter(f)}>{f}</button>)}
        </div>
        <SearchBox id="appointment-search" value={search} onChange={setSearch} />
      </div>
      <div className="panel"><AppointmentTable rows={rows} act={act} empty={search ? 'No appointments match your search.' : 'No appointments here.'} /></div>
    </section>
  )
}

const canLogIn = (phone: string) => /^[6-9]\d{9}$/.test(phone)
function Patients({ patients, act }: { patients: Patient[]; act: Act }) {
  const [search, setSearch] = useState('')
  const rows = patients.filter((p) => `${p.name} ${p.phone}`.toLowerCase().includes(search.trim().toLowerCase()))
  return (
    <section>
      <div className="page-head"><h1>Patients</h1><p className="muted">{rows.length} of {patients.length}</p></div>
      <div className="tools"><SearchBox id="patient-search" value={search} onChange={setSearch} /></div>
      <div className="panel">{rows.length === 0 ? <p className="empty">No patients found.</p> : (
        <table className="stack">
          <thead><tr><th>Patient</th><th>Bookings</th><th>Last appointment</th><th>Online login</th><th><span className="sr">Actions</span></th></tr></thead>
          <tbody>
            {rows.map((p) => (
              <tr key={p.id}>
                <td data-label="Patient"><b>{p.name}</b><small>{p.phone}</small></td>
                <td data-label="Bookings">{p.appointments}</td>
                <td data-label="Last appointment">{p.lastAppointment ? <>{formatDate(p.lastAppointment)}<small className="cap">{p.lastStatus}</small></> : 'None'}</td>
                <td data-label="Online login">{p.hasLogin ? 'Active' : 'Not set up'}</td>
                <td className="row-actions">
                  <button type="button" className="link" onClick={() => act({ kind: 'book', patient: p })}>Book</button>
                  {canLogIn(p.phone) && <button type="button" className="link" onClick={() => act({ kind: 'code', patient: p })}>Login code</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}</div>
    </section>
  )
}

function CodeDialog({ patient, onClose }: { patient: Patient; onClose: () => void }) {
  const [result, setResult] = useState<{ code: string; valid_hours: number }>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const create = async () => {
    setBusy(true)
    setError('')
    try { setResult(await api.loginCode(patient.id)) } catch (e) { setError(messageOf(e)) }
    setBusy(false)
  }
  return (
    <Dialog title="Login code" className="small" onClose={onClose}>
      {result ? (
        <>
          <p>Give this code to <b>{patient.name}</b>:</p>
          <p className="code">{result.code.slice(0, 4)} {result.code.slice(4)}</p>
          <p className="muted">It works once, for {result.valid_hours} hours, with the number {patient.phone}. You will not see it again.</p>
          <footer className="dialog-foot"><button type="button" className="button primary" onClick={onClose}>Done</button></footer>
        </>
      ) : (
        <>
          <p>This lets <b>{patient.name}</b> ({patient.phone}) set a password and see all their appointments.</p>
          <p className="muted">Check who you are talking to before you share it.</p>
          <ErrorNote>{error}</ErrorNote>
          <footer className="dialog-foot">
            <button type="button" className="button quiet" onClick={onClose}>Not now</button>
            <button type="button" className="button primary" disabled={busy} onClick={create}>{busy ? 'Creating…' : 'Create code'}</button>
          </footer>
        </>
      )}
    </Dialog>
  )
}

export default function StaffApp({ onLogout }: { onLogout: () => void }) {
  const [page, setPage] = useState<Page>('Dashboard')
  const [data, setData] = useState<{ appointments: Appointment[]; patients: Patient[]; doctors: Doctor[]; schedule: Schedule }>()
  const [open, setOpen] = useState<Open>()
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    Promise.all([api.allAppointments(), api.patients(), api.doctors(), api.schedule()])
      .then(([appointments, patients, doctors, schedule]) => { setData({ appointments, patients, doctors, schedule }); setError('') })
      .catch((e) => setError(messageOf(e)))
  }, [])
  useEffect(load, [load])
  useEffect(() => {
    if (!notice) return
    const timer = setTimeout(() => setNotice(''), 5000)
    return () => clearTimeout(timer)
  }, [notice])
  const call = useCall(load)

  const close = () => setOpen(undefined)
  const done = (message: string) => { close(); setNotice(message); load() }

  return (
    <>
      <Shell
        who="Clinic staff" onLogout={onLogout}
        nav={PAGES.map((name) => ({ name, icon: ICONS[name], active: name === page, onClick: () => setPage(name) }))}
      >
        <ErrorNote>{error && <>{error} <button type="button" className="link" onClick={load}>Try again</button></>}</ErrorNote>
        {!data && !error && <p className="empty" role="status">Loading…</p>}
        {data && page === 'Dashboard' && <Dashboard appointments={data.appointments} doctors={data.doctors} schedule={data.schedule} act={setOpen} onCall={call.start} />}
        {data && page === 'Appointments' && <Appointments appointments={data.appointments} act={setOpen} />}
        {data && page === 'Patients' && <Patients patients={data.patients} act={setOpen} />}
        {data && page === 'Timing' && <>
          <Timing doctors={data.doctors} schedule={data.schedule} onDone={done} />
          <Conflicts appointments={data.appointments} schedule={data.schedule} act={setOpen} />
        </>}
      </Shell>
      {notice && <p className="toast" role="status">{notice}</p>}
      {call.status !== 'idle' && <CallDialog call={call} />}
      {open?.kind === 'book' && (
        <BookingDialog
          doctors={data?.doctors ?? []} patient={open.patient} askPatient onClose={close}
          onSubmit={async ({ doctor, start, name, phone }) => {
            await api.bookFor(name, phone, doctor.id, start)
            done(`Booked ${name} for ${formatDay(start)}, ${formatTime(start)}.`)
          }}
        />
      )}
      {open?.kind === 'move' && (
        <BookingDialog
          doctors={data?.doctors ?? []} moving={open.appointment} onClose={close}
          onSubmit={async ({ start }) => {
            await api.rescheduleFor(open.appointment, start)
            done(`Moved to ${formatDay(start)}, ${formatTime(start)}.`)
          }}
        />
      )}
      {open?.kind === 'cancel' && (
        <CancelDialog
          appointment={open.appointment} onClose={close}
          onConfirm={async () => { await api.cancelFor(open.appointment); done('Appointment cancelled.') }}
        />
      )}
      {open?.kind === 'code' && <CodeDialog patient={open.patient} onClose={() => { close(); load() }} />}
    </>
  )
}
