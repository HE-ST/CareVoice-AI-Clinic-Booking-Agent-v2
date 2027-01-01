import { useEffect, useRef, type InputHTMLAttributes, type ReactNode } from 'react'
import { AudioLines, X } from 'lucide-react'
import { statusOf, type Appointment } from './api'

export function Logo() {
  return <span className="logo"><AudioLines size={22} aria-hidden />CareVoice</span>
}

export function Dialog({ title, onClose, children, className = '', hideClose = false }: {
  title: string; onClose: () => void; children: ReactNode; className?: string; hideClose?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dialog = ref.current
    dialog?.showModal()
    return () => dialog?.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className={`dialog ${className}`}
      aria-label={title}
      // While the close button is hidden, Escape must not end what is going on.
      onCancel={(e) => { e.preventDefault(); if (!hideClose) onClose() }}
      onClose={() => { if (!ref.current?.open) onClose() }}
    >
      <header className="dialog-head">
        <h2>{title}</h2>
        {!hideClose && <button type="button" className="icon-button" aria-label="Close" onClick={onClose}><X size={20} /></button>}
      </header>
      {children}
    </dialog>
  )
}

export function Field({ label, hint, id, ...input }: { label: string; hint?: string; id: string } & InputHTMLAttributes<HTMLInputElement>) {
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <input id={id} aria-describedby={hint ? `${id}-hint` : undefined} {...input} />
      {hint && <small id={`${id}-hint`}>{hint}</small>}
    </div>
  )
}

export function PhoneField({ value, onChange, id, label = 'Mobile number' }: { value: string; onChange: (v: string) => void; id: string; label?: string }) {
  return (
    <Field
      id={id} label={label} type="tel" inputMode="numeric" autoComplete="tel-national" required
      pattern="[6-9][0-9]{9}" title="A 10-digit Indian mobile number" maxLength={10} placeholder="10 digits"
      value={value} onChange={(e) => onChange(e.target.value.replace(/\D/g, ''))}
    />
  )
}

export function Status({ appointment }: { appointment: Appointment }) {
  const status = statusOf(appointment)
  return <span className={`status ${status.toLowerCase()}`}>{status}</span>
}

export function ErrorNote({ children }: { children: ReactNode }) {
  return children ? <p className="error" role="alert">{children}</p> : null
}
