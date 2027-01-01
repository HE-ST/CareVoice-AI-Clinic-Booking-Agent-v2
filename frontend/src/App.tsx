import { useEffect, useState } from 'react'
import { api, messageOf, onSessionEnded, type User } from './api'
import AuthPage from './AuthPage'
import PatientApp from './PatientApp'
import StaffApp from './StaffApp'
import './App.css'

export default function App() {
  // undefined while checking, null when nobody is logged in.
  const [user, setUser] = useState<User | null>()
  const [notice, setNotice] = useState('')

  useEffect(() => {
    api.me().then(setUser).catch((e) => { setUser(null); setNotice(messageOf(e)) })
    // Unmounting the dashboards also drops all patient data and ends any call.
    return onSessionEnded(() => { setUser(null); setNotice('Your session has ended. Please log in again.') })
  }, [])

  const logout = async () => {
    try {
      await api.logout()
      setNotice('')
      setUser(null)
    } catch (e) {
      window.alert(`You are still logged in. ${messageOf(e)}`)
    }
  }

  if (user === undefined) return <p className="empty" role="status">Loading…</p>
  if (user === null) return <AuthPage notice={notice} onUser={(u) => { setNotice(''); setUser(u) }} />
  return user.role === 'staff'
    ? <StaffApp onLogout={logout} />
    : <PatientApp name={user.name} onLogout={logout} />
}
