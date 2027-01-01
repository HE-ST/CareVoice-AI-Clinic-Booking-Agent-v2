import { useCallback, useEffect, useRef, useState } from 'react'
import type { Room } from 'livekit-client'
import { api, messageOf } from './api'

export type CallStatus = 'idle' | 'connecting' | 'live' | 'reconnecting' | 'ended' | 'error'
export interface Line { id: string; mine: boolean; text: string }

/** One voice call with the AI receptionist. onEnded runs after each call. */
export function useCall(onEnded: () => void) {
  const room = useRef<Room | null>(null)
  // Goes up on every start and end, so a slow connection can tell it was cancelled.
  const attempt = useRef(0)
  const audio = useRef<HTMLDivElement>(null)
  const [status, setStatus] = useState<CallStatus>('idle')
  const [error, setError] = useState('')
  const [lines, setLines] = useState<Line[]>([])
  const [seconds, setSeconds] = useState(0)
  const [muted, setMuted] = useState(false)
  const [aiSpeaking, setAiSpeaking] = useState(false)

  const hangUp = useCallback(() => {
    attempt.current += 1
    const current = room.current
    room.current = null
    void current?.disconnect()
    audio.current?.replaceChildren()
  }, [])
  useEffect(() => hangUp, [hangUp])

  useEffect(() => {
    if (status !== 'live') return
    const timer = setInterval(() => setSeconds((s) => s + 1), 1000)
    return () => clearInterval(timer)
  }, [status])

  const finish = useCallback(() => {
    hangUp()
    setStatus('ended')
    setAiSpeaking(false)
    onEnded()
  }, [hangUp, onEnded])

  const start = async () => {
    hangUp()
    const mine = attempt.current
    const cancelled = () => attempt.current !== mine
    setStatus('connecting')
    setError('')
    setLines([])
    setSeconds(0)
    setMuted(false)
    try {
      const [{ Room, RoomEvent, Track }, { token, url }] = await Promise.all([import('livekit-client'), api.callToken()])
      if (cancelled()) return
      const r = new Room({ adaptiveStream: true })
      room.current = r
      r.on(RoomEvent.TrackSubscribed, (t) => { if (t.kind === Track.Kind.Audio) audio.current?.appendChild(t.attach()) })
      r.on(RoomEvent.TrackUnsubscribed, (t) => t.detach().forEach((e) => e.remove()))
      r.on(RoomEvent.ActiveSpeakersChanged, (speakers) => setAiSpeaking(speakers.some((p) => !p.isLocal)))
      r.on(RoomEvent.Reconnecting, () => setStatus('reconnecting'))
      r.on(RoomEvent.Reconnected, () => setStatus('live'))
      r.on(RoomEvent.Disconnected, () => { if (room.current === r) finish() })
      r.on(RoomEvent.TranscriptionReceived, (segments, participant) => {
        setLines((previous) => {
          const next = [...previous]
          for (const s of segments) {
            const line = { id: s.id, mine: Boolean(participant?.isLocal), text: s.text }
            const i = next.findIndex((x) => x.id === s.id)
            if (i >= 0) next[i] = line
            else next.push(line)
          }
          return next
        })
      })
      await r.connect(url, token)
      await r.startAudio()
      await r.localParticipant.setMicrophoneEnabled(true)
      if (cancelled()) return
      setStatus('live')
    } catch (e) {
      if (cancelled()) return
      hangUp()
      const blocked = e instanceof DOMException && e.name === 'NotAllowedError'
      setError(blocked ? 'Your browser blocked the microphone. Allow it for this site, then call again.' : messageOf(e))
      setStatus('error')
    }
  }

  const toggleMute = async () => {
    await room.current?.localParticipant.setMicrophoneEnabled(muted)
    setMuted(!muted)
  }
  const close = () => {
    hangUp()
    setStatus('idle')
  }

  return { status, error, lines, seconds, muted, aiSpeaking, audio, start, end: finish, close, toggleMute }
}
