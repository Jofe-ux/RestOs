import { useEffect, useRef } from 'react'

interface Message {
  type: string
  seq?: number
  head?: number
  more?: boolean
}

const RETRY_MS = [1000, 2000, 5000, 10000, 30000]

/**
 * Canal en vivo del restaurante (TIEMPO_REAL §2). El servidor numera los eventos sin huecos: si llega uno
 * salteado, o al reconectar, se pide la reanudación desde el último visto (AC-RT-14).
 */
export function useLiveEvents(onEvent: () => void) {
  const handler = useRef(onEvent)
  useEffect(() => {
    handler.current = onEvent
  })

  useEffect(() => {
    if (typeof WebSocket === 'undefined') return
    let socket: WebSocket | null = null
    let timer: ReturnType<typeof setTimeout> | undefined
    let last: number | null = null
    let resuming = false
    let attempts = 0
    let closed = false

    const send = (message: object) => socket?.readyState === WebSocket.OPEN && socket.send(JSON.stringify(message))
    const resume = () => {
      if (resuming || last === null) return
      resuming = true
      send({ type: 'resume', channel: 'tenant', after: last })
    }

    const connect = () => {
      socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/`)
      socket.onopen = () => {
        attempts = 0
        resuming = false
        send({ type: 'subscribe', channel: 'tenant' })
        resume()
      }
      socket.onmessage = (event) => {
        const message = JSON.parse(String(event.data)) as Message
        if (message.type === 'resumed') {
          resuming = false
          if (message.more) resume()
          return
        }
        // Un evento se reconoce por su número de secuencia; `type` es el tipo de evento.
        if (typeof message.seq !== 'number') return
        if (last !== null && message.seq <= last) return // repetido
        if (last !== null && message.seq > last + 1) return resume() // hueco: no se aplica hasta recibir lo anterior
        last = message.seq
        handler.current()
      }
      socket.onclose = (event) => {
        // 4401: la sesión ya no vale; no tiene sentido insistir.
        if (closed || event.code === 4401) return
        timer = setTimeout(connect, RETRY_MS[Math.min(attempts++, RETRY_MS.length - 1)])
      }
    }

    connect()
    return () => {
      closed = true
      clearTimeout(timer)
      socket?.close()
    }
  }, [])
}
