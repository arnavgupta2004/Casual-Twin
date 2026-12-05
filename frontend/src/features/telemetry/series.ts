/** The seven telemetry variables charted on the telemetry page (column names from /simulator/generate). */
export const TELEMETRY_SERIES = [
  { key: 'outlet_temperature', title: 'Outlet temperature' },
  { key: 'coolant_pressure', title: 'Coolant pressure' },
  { key: 'effective_coolant_flow', title: 'Coolant flow' },
  { key: 'coolant_command', title: 'Coolant command' },
  { key: 'bearing_temperature', title: 'Bearing temperature' },
  { key: 'vibration', title: 'Vibration' },
  { key: 'failure_risk', title: 'Failure risk (60-min horizon)' },
] as const
