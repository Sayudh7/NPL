import { useEffect, useRef, useState } from 'react'

const WS_BASE_URL =
  import.meta.env.VITE_WS_BASE_URL ||
  `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws`

export function useLiveMatchWebSocket(matchId, enabled, onScorecardUpdate) {
  const [connectionState, setConnectionState] = useState('idle')
  const callbackRef = useRef(onScorecardUpdate)
  const retryDelayRef = useRef(1000)

  useEffect(() => {
    callbackRef.current = onScorecardUpdate
  }, [onScorecardUpdate])

  useEffect(() => {
    if (!enabled || !matchId) {
      setConnectionState('idle')
      return undefined
    }

    let ws = null
    let closedByUnmount = false
    let reconnectTimer = null
    let pingTimer = null

    const connect = () => {
      if (closedByUnmount) return
      setConnectionState('connecting')
      ws = new WebSocket(`${WS_BASE_URL}/matches/${matchId}`)

      ws.onopen = () => {
        retryDelayRef.current = 1000
        setConnectionState('connected')
        pingTimer = window.setInterval(() => {
          if (ws && ws.readyState === WebSocket.OPEN) {
            ws.send('ping')
          }
        }, 25000)
      }

      ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data)
          if (msg.payload?.scorecard && callbackRef.current) {
            callbackRef.current(msg.payload.scorecard, msg.event)
          }
        } catch {
          // Ignore non-JSON frames
        }
      }

      ws.onclose = () => {
        if (pingTimer) window.clearInterval(pingTimer)
        if (closedByUnmount) return
        setConnectionState('reconnecting')
        const delay = retryDelayRef.current
        retryDelayRef.current = Math.min(delay * 2, 15000)
        reconnectTimer = window.setTimeout(connect, delay)
      }

      ws.onerror = () => {
        if (ws) ws.close()
      }
    }

    connect()

    return () => {
      closedByUnmount = true
      if (reconnectTimer) window.clearTimeout(reconnectTimer)
      if (pingTimer) window.clearInterval(pingTimer)
      if (ws) ws.close()
    }
  }, [enabled, matchId])

  return { connectionState }
}
