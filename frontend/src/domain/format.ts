/** Number formatting. Risk quantities are absolute window-mean failure probabilities (0–1), never percentages. */

export function fmtRisk(x: number | null | undefined, digits = 3): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—'
  if (x !== 0 && Math.abs(x) < 10 ** -digits) return x.toExponential(1)
  return x.toFixed(digits)
}

export function fmtSigned(x: number | null | undefined, digits = 4): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—'
  const s = Math.abs(x) < 10 ** -digits && x !== 0 ? x.toExponential(1) : x.toFixed(digits)
  return x > 0 ? `+${s}` : s
}

export function fmtNum(x: number | null | undefined, digits = 2): string {
  if (x === null || x === undefined || !Number.isFinite(x)) return '—'
  return x.toLocaleString('en-US', { maximumFractionDigits: digits, minimumFractionDigits: 0 })
}

export function fmtProb(p: number): string {
  return `${(p * 100).toFixed(p * 100 % 1 === 0 ? 0 : 2)}%`
}
