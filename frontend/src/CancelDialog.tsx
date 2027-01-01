import { useState } from 'react'
import { formatLongDay, formatTime, messageOf, type Appointment } from './api'
import { Dialog, ErrorNote } from './ui'

export default function CancelDialog({ appointment, onConfirm, onClose }: {
  appointment: Appointment; onConfirm: () => Promise<void>; onClose: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const confirm = async () => {
    setBusy(true)
    setError('')
    try {
      await onConfirm()
    } catch (e) {
      setError(messageOf(e))
      setBusy(false)
    }
  }
  return (
    <Dialog title="Cancel this appointment?" className="small" onClose={onClose}>
      <p><b>{formatLongDay(appointment.start)} at {formatTime(appointment.start)}</b><br />{appointment.patientName} with {appointment.doctor}</p>
      <p className="muted">The time will be free for other patients.</p>
      <ErrorNote>{error}</ErrorNote>
      <footer className="dialog-foot">
        <button type="button" className="button quiet" onClick={onClose}>Keep it</button>
        <button type="button" className="button danger" disabled={busy} onClick={confirm}>{busy ? 'Cancelling…' : 'Cancel appointment'}</button>
      </footer>
    </Dialog>
  )
}
