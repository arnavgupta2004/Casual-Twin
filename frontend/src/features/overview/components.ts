/** Which physical component each scenario fault and each tested action concerns (for the diagram). */

import type { ScenarioName } from '../../domain/types'

export type Component = 'compressor' | 'bearing' | 'exchanger' | 'pump'

export const SCENARIO_COMPONENT: Partial<Record<ScenarioName, Component>> = {
  COOLING_BLOCKAGE: 'exchanger',
  PUMP_DEGRADATION: 'pump',
  BEARING_WEAR: 'bearing',
  OVERLOAD_CONDITION: 'compressor',
}

/** Component on which each tested action intervenes (variable in the action catalogue). */
export const ACTION_COMPONENT: Record<string, Component> = {
  CLEAN_EXCHANGER: 'exchanger',
  REPLACE_PUMP: 'pump',
  REPLACE_BEARING: 'bearing',
  REDUCE_LOAD_065: 'compressor',
  REDUCE_LOAD_050: 'compressor',
  COOLANT_COMMAND_090: 'pump',
  COOLANT_COMMAND_100: 'pump',
}
