import type { ReactNode } from 'react'
import { CausalTwinApi } from '../api/endpoints'
import { ApiContext } from './apiContextValue'

let singleton: CausalTwinApi | null = null
function defaultApi(): CausalTwinApi {
  singleton ??= new CausalTwinApi()
  return singleton
}

/** Supplies the API client; tests inject one backed by a fake fetch. */
export function ApiProvider({ api, children }: { api?: CausalTwinApi; children: ReactNode }) {
  return <ApiContext.Provider value={api ?? defaultApi()}>{children}</ApiContext.Provider>
}
