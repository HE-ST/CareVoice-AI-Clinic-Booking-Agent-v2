// The Vite dev server forwards /api to the Python backend (see vite.config.ts).
const API_BASE = (import.meta.env.VITE_API_BASE as string | undefined) || '/api'
export const TIME_ZONE = 'Asia/Kolkata'

export type User = { role: 'staff' } | { role: 'patient'; name: string; phone: string }
export interface Doctor { id: number; name: string; specialty: string | null; minutes: number; hours: string }
export interface Appointment {
  id: number
  doctorId: number
  doctor: string
  specialty: string | null
  patientName: string
  patientPhone: string
  start: string
  status: 'confirmed' | 'cancelled' | 'pending' | 'completed'
}
export interface Patient {
  id: number
  name: string
  phone: string
  appointments: number
  lastAppointment: string | null
  lastStatus: string | null
  hasLogin: boolean
}
/** One day's free start times; `closed` says why the doctor is not working. */
export interface DaySlots { day: string; closed: 'leave' | 'day off' | null; free: string[] }
/** Working time on one weekday (1 is Monday), as HH:MM in clinic time. */
export interface Sitting { weekday: number; opens: string; closes: string }
export interface Schedule {
  hours: (Sitting & { doctorId: number })[]
  leave: { id: number; doctorId: number; first: string; last: string }[]
  /** Upcoming bookings that fall outside working hours or on a day off. */
  conflicts: number[]
}

const SESSION_ENDED = 'clinic-session-ended'
export function onSessionEnded(handler: () => void) {
  window.addEventListener(SESSION_ENDED, handler)
  return () => window.removeEventListener(SESSION_ENDED, handler)
}

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

async function call<T>(path: string, body?: unknown, method = body === undefined ? 'GET' : 'POST'): Promise<T> {
  let response: Response
  try {
    response = await fetch(API_BASE + path, {
      method,
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Could not reach the clinic. Check your connection and try again.')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) window.dispatchEvent(new Event(SESSION_ENDED))
    const detail = data?.detail
    const fallback = response.status === 422 ? 'Please check the details and try again.' : 'Something went wrong. Please try again.'
    throw new ApiError(response.status, typeof detail === 'string' ? detail : fallback)
  }
  // Bookings that fail come back as HTTP 200 with { success: false, message }.
  if (data?.success === false) throw new ApiError(200, data.message || 'That did not work. Please try again.')
  return data as T
}

interface RawAppointment {
  appointment_id: number; doctor_id: number; doctor: string; specialty: string | null
  patient_name: string; patient_phone: string; start_time: string; status: Appointment['status']
}
const toAppointment = (a: RawAppointment): Appointment => ({
  id: a.appointment_id, doctorId: a.doctor_id, doctor: a.doctor, specialty: a.specialty,
  patientName: a.patient_name, patientPhone: a.patient_phone, start: a.start_time, status: a.status,
})

interface RawPatient {
  patient_id: number; full_name: string; phone: string; total_appointments: number
  last_appointment: string | null; last_appointment_status: string | null; has_login: boolean
}

export const api = {
  async me(): Promise<User | null> {
    const user = await call<User | { role: null }>('/auth/me')
    return user.role ? user : null
  },
  staffLogin: (password: string) => call<User>('/auth/login', { password }),
  patientLogin: (phone: string, password: string) => call<User>('/auth/patient/login', { phone, password }),
  patientSignup: (name: string, phone: string, password: string) => call<User>('/auth/patient/signup', { name, phone, password }),
  patientRedeem: (phone: string, code: string, password: string) => call<User>('/auth/patient/redeem', { phone, code, password }),
  logout: () => call('/auth/logout', {}),

  async doctors(): Promise<Doctor[]> {
    const rows = await call<{ id: number; name: string; specialty: string | null; appointment_duration_minutes: number; hours: string }[]>('/doctors')
    return rows.map((d) => ({ id: d.id, name: d.name, specialty: d.specialty, minutes: d.appointment_duration_minutes, hours: d.hours }))
  },
  slots: (doctorId: number, firstDay: string, days: number, excludeId?: number) =>
    call<DaySlots[]>(`/slots?doctor_id=${doctorId}&first_day=${firstDay}&days=${days}${excludeId ? `&exclude_appointment_id=${excludeId}` : ''}`),

  // Staff
  allAppointments: async () => (await call<RawAppointment[]>('/appointments/all')).map(toAppointment),
  patients: async (): Promise<Patient[]> =>
    (await call<RawPatient[]>('/patients')).map((p) => ({
      id: p.patient_id, name: p.full_name, phone: p.phone, appointments: p.total_appointments,
      lastAppointment: p.last_appointment, lastStatus: p.last_appointment_status, hasLogin: p.has_login,
    })),
  bookFor: (name: string, phone: string, doctorId: number, start: string) =>
    call('/appointments', { patient_name: name, patient_phone: phone, doctor_id: doctorId, start_time: start }),
  cancelFor: (a: Appointment) => call(`/appointments/${a.id}/cancel`, { patient_phone: a.patientPhone }),
  rescheduleFor: (a: Appointment, start: string) =>
    call(`/appointments/${a.id}/reschedule`, { patient_phone: a.patientPhone, new_start_time: start }),
  loginCode: (patientId: number) => call<{ code: string; valid_hours: number }>(`/patients/${patientId}/login-code`, {}),

  async schedule(): Promise<Schedule> {
    const raw = await call<{
      hours: (Sitting & { doctor_id: number })[]
      leave: { id: number; doctor_id: number; first_day: string; last_day: string }[]
      conflicts: number[]
    }>('/schedule')
    return {
      hours: raw.hours.map(({ doctor_id, ...h }) => ({ doctorId: doctor_id, ...h })),
      leave: raw.leave.map((l) => ({ id: l.id, doctorId: l.doctor_id, first: l.first_day, last: l.last_day })),
      conflicts: raw.conflicts,
    }
  },
  saveHours: (doctorId: number, hours: Sitting[]) => call(`/doctors/${doctorId}/hours`, { hours }),
  addLeave: (doctorId: number | null, first: string, last: string) =>
    call('/leave', { doctor_id: doctorId, first_day: first, last_day: last }),
  removeLeave: (id: number) => call(`/leave/${id}/remove`, {}),

  // Patients
  myAppointments: async () => (await call<RawAppointment[]>('/me/appointments')).map(toAppointment),
  bookMine: (doctorId: number, start: string) => call('/me/appointments', { doctor_id: doctorId, start_time: start }),
  cancelMine: (a: Appointment) => call(`/me/appointments/${a.id}/cancel`, {}),
  rescheduleMine: (a: Appointment, start: string) => call(`/me/appointments/${a.id}/reschedule`, { new_start_time: start }),

  callToken: () => call<{ token: string; url: string }>('/token', {}),
}

export const messageOf = (e: unknown) => (e instanceof Error ? e.message : 'Something went wrong. Please try again.')

const format = (options: Intl.DateTimeFormatOptions) => {
  const formatter = new Intl.DateTimeFormat('en-IN', { timeZone: TIME_ZONE, ...options })
  return (iso: string | Date) => formatter.format(new Date(iso))
}
export const formatDay = format({ weekday: 'short', day: 'numeric', month: 'short' })
export const formatLongDay = format({ weekday: 'long', day: 'numeric', month: 'long' })
export const formatDate = format({ day: 'numeric', month: 'short', year: 'numeric' })
export const formatDayNumber = format({ day: 'numeric' })
export const formatMonth = format({ month: 'short' })
export const formatTime = format({ hour: 'numeric', minute: '2-digit', hour12: true })
const isoDay = new Intl.DateTimeFormat('en-CA', { timeZone: TIME_ZONE })
export const dayKey = (iso: string | Date) => isoDay.format(new Date(iso))
export const addDays = (day: string, n: number) => {
  const date = new Date(`${day}T12:00:00Z`)
  date.setUTCDate(date.getUTCDate() + n)
  return date.toISOString().slice(0, 10)
}

export const isUpcoming = (a: Appointment) => a.status === 'confirmed' && new Date(a.start) > new Date()
export const statusOf = (a: Appointment) =>
  a.status === 'confirmed' ? (isUpcoming(a) ? 'Confirmed' : 'Past') : a.status[0].toUpperCase() + a.status.slice(1)
export const byStart = (a: Appointment, b: Appointment) => a.start.localeCompare(b.start)
