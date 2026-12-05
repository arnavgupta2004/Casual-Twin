import { useCallback, useEffect, useState } from 'react'
import type { ActionsResponse, HealthResponse, ScenariosResponse } from '../domain/types'
import { useApi } from './useApi'

export type ConnState = 'checking' | 'online' | 'offline'

export interface SystemStatus {
  conn: ConnState
  health: HealthResponse | null
  actions: ActionsResponse | null
  scenarios: ScenariosResponse | null
  /** when the last check completed (real timestamp of the last request, not a live feed) */
  checkedAt: Date | null
  error: unknown
  refresh: () => void
}

/** Checks /health, /api/v1/optimizer/actions and /api/v1/simulator/scenarios on mount and on demand. */
export function useSystemStatus(): SystemStatus {
  const api = useApi()
  const [state, setState] = useState<Omit<SystemStatus, 'refresh'>>({
    conn: 'checking', health: null, actions: null, scenarios: null, checkedAt: null, error: null,
  })
  const [tick, setTick] = useState(0)

  useEffect(() => {
    const ctl = new AbortController()
    Promise.all([api.health(ctl.signal), api.actions(ctl.signal), api.scenarios(ctl.signal)])
      .then(([health, actions, scenarios]) => {
        setState({ conn: 'online', health, actions, scenarios, checkedAt: new Date(), error: null })
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        setState({ conn: 'offline', health: null, actions: null, scenarios: null, checkedAt: new Date(), error })
      })
    return () => ctl.abort()
  }, [api, tick])

  const refresh = useCallback(() => {
    setState((s) => ({ ...s, conn: 'checking' }))
    setTick((t) => t + 1)
  }, [])
  return { ...state, refresh }
}
