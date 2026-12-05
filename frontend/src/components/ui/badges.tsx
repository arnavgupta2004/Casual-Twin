import { DECISION_META, reliabilityMeta, statusMeta } from '../../domain/meta'
import type { DecisionCategory } from '../../domain/types'
import { Badge } from './primitives'

export function StatusBadge({ status }: { status: string }) {
  const m = statusMeta(status)
  return <Badge tone={m.tone} title={status}>{m.label}</Badge>
}

export function DecisionBadge({ decision, large = false }: { decision: DecisionCategory; large?: boolean }) {
  const m = DECISION_META[decision] ?? { label: decision, tone: 'neutral' as const }
  return (
    <Badge tone={m.tone} title={decision} className={large ? 'px-2.5 py-1 text-[12.5px] tracking-wide uppercase' : ''}>
      {m.label}
    </Badge>
  )
}

export function ReliabilityBadge({ reliability }: { reliability: string | null | undefined }) {
  const m = reliabilityMeta(reliability)
  return <Badge tone={m.tone} title={reliability ?? undefined}>{m.label}</Badge>
}
