import { useEffect, useRef } from 'react'
import { Mic, MicOff, Phone, PhoneOff } from 'lucide-react'
import type { useCall } from './useCall'
import { Dialog } from './ui'

const BARS = Array.from({ length: 13 }, (_, i) => 24 + Math.round(70 * Math.abs(Math.sin(i * 1.7)) * Math.sin(((i + 1) / 14) * Math.PI)))
const clock = (s: number) => `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`

export default function CallDialog({ call }: { call: ReturnType<typeof useCall> }) {
  const { status, error, lines, seconds, muted, aiSpeaking, audio, start, end, close, toggleMute } = call
  const bottom = useRef<HTMLDivElement>(null)
  useEffect(() => { bottom.current?.scrollIntoView({ block: 'nearest' }) }, [lines])

  const active = status === 'connecting' || status === 'live' || status === 'reconnecting'
  const state = {
    idle: '', connecting: 'Connecting…', reconnecting: 'Reconnecting…', ended: 'Call ended', error: 'Call failed',
    live: aiSpeaking ? 'Receptionist is speaking' : muted ? 'You are muted' : 'Listening to you',
  }[status]

  return (
    <Dialog title="Clinic receptionist" className="call" hideClose={active} onClose={close}>
      <div className={`wave ${status === 'live' ? 'on' : ''} ${aiSpeaking ? 'speaking' : ''}`} aria-hidden>
        {BARS.map((height, i) => <i key={i} style={{ height: `${height}%`, animationDelay: `${(i % 7) * 0.12}s` }} />)}
      </div>
      <div className="call-state">
        <p role="status">{state}</p>
        <span>{clock(seconds)}</span>
      </div>
      <div className="transcript" role="log" aria-label="Transcript">
        {status === 'error' && <p className="error" role="alert">{error}</p>}
        {lines.length === 0 && active && <p className="hint">Say hello, then ask to book, move or cancel an appointment.</p>}
        {lines.map((line) => (
          <p key={line.id} className={line.mine ? 'line mine' : 'line'}><b>{line.mine ? 'You' : 'Receptionist'}</b>{line.text}</p>
        ))}
        <div ref={bottom} />
      </div>
      <div className="call-actions">
        {active ? (
          <>
            <button type="button" className="round" disabled={status !== 'live'} aria-pressed={muted} onClick={toggleMute}>
              {muted ? <MicOff size={22} /> : <Mic size={22} />}<span>{muted ? 'Unmute' : 'Mute'}</span>
            </button>
            <button type="button" className="round end" onClick={end}><PhoneOff size={22} /><span>End call</span></button>
          </>
        ) : (
          <button type="button" className="round start" onClick={start}><Phone size={22} /><span>Call again</span></button>
        )}
      </div>
      <div ref={audio} hidden />
    </Dialog>
  )
}
