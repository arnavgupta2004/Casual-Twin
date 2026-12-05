import { useCallback, useRef, useState } from 'react'
import type { RecommendRequest, RecommendResponse } from '../domain/types'
import { useApi } from './useApi'

export interface RecommendationState {
  request: RecommendRequest | null
  result: RecommendResponse | null
  error: unknown
  loading: boolean
  /** wall-clock time the result was received */
  receivedAt: Date | null
}

/** One in-flight recommendation call at a time; a new call aborts the previous one. */
export function useRecommendation() {
  const api = useApi()
  const [state, setState] = useState<RecommendationState>({
    request: null, result: null, error: null, loading: false, receivedAt: null,
  })
  const ctl = useRef<AbortController | null>(null)

  const run = useCallback(async (req: RecommendRequest): Promise<RecommendResponse | null> => {
    ctl.current?.abort()
    const c = new AbortController()
    ctl.current = c
    setState((s) => ({ ...s, request: req, loading: true, error: null }))
    try {
      const result = await api.recommend(req, c.signal)
      setState({ request: req, result, error: null, loading: false, receivedAt: new Date() })
      return result
    } catch (error) {
      if (error instanceof DOMException && error.name === 'AbortError') return null
      // a failed request clears the previous result so stale output is never shown as current
      setState({ request: req, result: null, error, loading: false, receivedAt: null })
      return null
    }
  }, [api])

  const reset = useCallback(() => {
    ctl.current?.abort()
    setState({ request: null, result: null, error: null, loading: false, receivedAt: null })
  }, [])

  return { ...state, run, reset }
}
