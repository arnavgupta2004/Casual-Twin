import { createContext } from 'react'
import type { CausalTwinApi } from '../api/endpoints'

export const ApiContext = createContext<CausalTwinApi | null>(null)
