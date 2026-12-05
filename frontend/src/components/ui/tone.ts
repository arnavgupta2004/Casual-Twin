import type { Tone } from '../../domain/meta'

export function cx(...parts: (string | false | null | undefined)[]): string {
  return parts.filter(Boolean).join(' ')
}

export const TONE_CLASSES: Record<Tone, { text: string; bg: string; border: string; dot: string }> = {
  good: { text: 'text-good', bg: 'bg-good/10', border: 'border-good/40', dot: 'bg-good' },
  conditional: { text: 'text-warn', bg: 'bg-warn/10', border: 'border-warn/40', dot: 'bg-warn' },
  neutral: { text: 'text-fg-muted', bg: 'bg-ink-700/50', border: 'border-ink-600', dot: 'bg-fg-subtle' },
  harm: { text: 'text-harm', bg: 'bg-harm/10', border: 'border-harm/45', dot: 'bg-harm' },
  constraint: { text: 'text-limit', bg: 'bg-limit/10', border: 'border-limit/45', dot: 'bg-limit' },
  info: { text: 'text-accent', bg: 'bg-accent/10', border: 'border-accent/40', dot: 'bg-accent' },
}
