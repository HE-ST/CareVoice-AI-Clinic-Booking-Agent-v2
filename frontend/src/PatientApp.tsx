import { useCallback, useEffect, useState } from 'react'
import { CalendarPlus } from 'lucide-react'
import { api, byStart, formatDate, formatDay, formatDayNumber, formatLongDay, formatMonth, formatTime, isUpcoming, messageOf, type Appointment, type Doctor } from './api'
import BookingDialog from './BookingDialog'
import CallDialog from './CallDialog'
import CancelDialog from './CancelDialog'
import Shell, { CallCard } from './Shell'
import { useCall } from './useCall'
import { ErrorNote, Status } from './ui'

type Open = { kind: 'book' } | { kind: 'move' | 'cancel'; appointment: Appointment }

export default function PatientApp({ name, onLogout }: { name: string; onLogout: () => void }) {
  const [data, setData] = useState<{ appointments: Appointment[]; doctors: Doctor[] }>()
  const [open, setOpen] = useState<Open>()
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const load = useCallback(() => {
    Promise.all([api.myAppointments(), api.doctors()])
      .then(([appointments, doctors]) => { setData({ appointments, doctors }); setError('') })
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
  const upcoming = data?.appointments.filter(isUpcoming).sort(byStart) ?? []
  const past = data?.appointments.filter((a) => !isUpcoming(a)) ?? []
  const [next, ...later] = upcoming

  const actions = (appointment: Appointment) => (
    <div className="row-actions">
      <button type="button" className="link" onClick={() => setOpen({ kind: 'move', appointment })}>Move</button>
      <button type="button" className="link red" onClick={() => setOpen({ kind: 'cancel', appointment })}>Cancel</button>
    </div>
  )

  return (
    <>
      <Shell who={name} onLogout={onLogout}>
        <ErrorNote>{error && <>{error} <button type="button" className="link" onClick={load}>Try again</button></>}</ErrorNote>
        {!data && !error && <p className="empty" role="status">Loading…</p>}
        {data && (
          <>
            <div className="page-head">
              <h1>Hello, {name.split(' ')[0]}</h1>
              <button type="button" className="button primary" onClick={() => setOpen({ kind: 'book' })}><CalendarPlus size={20} />Book appointment</button>
            </div>
            <section className="ticket">
              {next ? (
                <>
                  <div className="ticket-day"><b>{formatDayNumber(next.start)}</b><span>{formatMonth(next.start)}</span></div>
                  <div className="ticket-info">
                    <p>Your next appointment</p>
                    <h2>{formatLongDay(next.start)}, {formatTime(next.start)}</h2>
                    <p>{next.doctor}, {next.specialty}</p>
                  </div>
                  {actions(next)}
                </>
              ) : (
                <div className="ticket-info"><h2>You have no upcoming appointments</h2><p>Book one here, or call the receptionist.</p></div>
              )}
            </section>
            <CallCard text="Book, move or cancel by voice. We already know it is you." onCall={call.start} />
            {later.length > 0 && (
              <section className="panel">
                <h2>Also booked</h2>
                <ul className="list">
                  {later.map((a) => (
                    <li key={a.id}><div><b>{formatDay(a.start)}, {formatTime(a.start)}</b><small>{a.doctor}, {a.specialty}</small></div>{actions(a)}</li>
                  ))}
                </ul>
              </section>
            )}
            <section className="panel">
              <h2>Past and cancelled</h2>
              {past.length === 0 ? <p className="empty">Your past visits will show here.</p> : (
                <ul className="list">
                  {past.map((a) => (
                    <li key={a.id}><div><b>{formatDate(a.start)}, {formatTime(a.start)}</b><small>{a.doctor}, {a.specialty}</small></div><Status appointment={a} /></li>
                  ))}
                </ul>
              )}
            </section>
          </>
        )}
      </Shell>
      {notice && <p className="toast" role="status">{notice}</p>}
      {call.status !== 'idle' && <CallDialog call={call} />}
      {open?.kind === 'book' && (
        <BookingDialog
          doctors={data?.doctors ?? []} onClose={close}
          onSubmit={async ({ doctor, start }) => {
            await api.bookMine(doctor.id, start)
            done(`Booked for ${formatDay(start)}, ${formatTime(start)}.`)
          }}
        />
      )}
      {open?.kind === 'move' && (
        <BookingDialog
          doctors={data?.doctors ?? []} moving={open.appointment} onClose={close}
          onSubmit={async ({ start }) => {
            await api.rescheduleMine(open.appointment, start)
            done(`Moved to ${formatDay(start)}, ${formatTime(start)}.`)
          }}
        />
      )}
      {open?.kind === 'cancel' && (
        <CancelDialog
          appointment={open.appointment} onClose={close}
          onConfirm={async () => { await api.cancelMine(open.appointment); done('Appointment cancelled.') }}
        />
      )}
    </>
  )
}
