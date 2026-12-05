import { useContext } from 'react'
import type { CausalTwinApi } from '../api/endpoints'
import { ApiContext } from './apiContextValue'

export function useApi(): CausalTwinApi {
  const api = useContext(ApiContext)
  if (!api) throw new Error('useApi must be used inside <ApiProvider>')
  return api
}
