import { useState } from 'react'
import { StatusBadge } from '../../components/ui/badges'
import { Button, KeyValue, Panel } from '../../components/ui/primitives'
import { primaryEvidence, supplementaryEvidence } from '../../domain/evidence'
import { fmtProb, fmtRisk, fmtSigned } from '../../domain/format'
import { flagMeta, scenarioLabel, splitFlags } from '../../domain/meta'
import { groupTrace, type TraceStage } from '../../domain/trace'
import type { RecommendResponse } from '../../domain/types'

/** Structured backend fields that back up one stage of the trace. Shown verbatim; nothing is generated. */
function StageDetail({ stage, r }: { stage: TraceStage; r: RecommendResponse }) {
  switch (stage.kind) {
    case 'request':
      return (
        <KeyValue items={[
          ['mode', r.scenario_mode],
          ['scenarios', (r.scenarios.length ? r.scenarios : [r.scenario]).filter(Boolean).join(', ')],
          ...(r.scenario_probabilities
            ? [['probabilities (operator-supplied)', Object.entries(r.scenario_probabilities).map(([s, p]) => `${s} ${fmtProb(p ?? 0)}`).join(' · ')] as [string, string]]
            : []),
          ...(r.probability_source ? [['probability source', r.probability_source] as [string, string]] : []),
          ['objective', r.objective_name],
        ]} />
      )
    case 'candidates':
      return <p className="text-[12px] text-fg-muted">{r.search_scope}</p>
    case 'evidence_basis':
      return <SupplementaryDetail r={r} />
    case 'selected_evidence': {
      const ev = primaryEvidence(r)
      if (ev.length === 0) return <p className="text-[12px] text-fg-subtle">No selected-action evidence (no action was selected).</p>
      return (
        <div className="space-y-3">
          {ev.map((e) => (
            <div key={e.scenario} className="rounded border border-ink-700 bg-ink-950/40 px-3 py-2">
              <div className="mb-1.5 flex flex-wrap items-center gap-2 text-[12px]">
                <span className="font-medium text-fg">{scenarioLabel(e.scenario)}</span>
                <StatusBadge status={e.status} />
                <span className="font-mono text-[11px] text-fg-subtle">{e.intervention}</span>
              </div>
              <KeyValue items={[
                ['sample size', `${e.n_episodes} paired episodes`],
                ['evidence stage · seed', `${e.evidence_stage} · ${e.seed}`],
                ['risk reduction', fmtSigned(e.mean)],
                ['conservative envelope', `[${fmtSigned(e.conservative_lower)}, ${fmtSigned(e.conservative_upper)}]`],
                ['decision bounds', `[${fmtSigned(e.decision_lower)}, ${fmtSigned(e.decision_upper)}]`],
                ['baseline → intervened risk', `${fmtRisk(e.baseline_mean_risk, 4)} → ${fmtRisk(e.intervened_mean_risk, 4)}`],
                ['reliability', `${e.reliability}${e.reliability_flags ? ` (${splitFlags(e.reliability_flags).map((f) => flagMeta(f).label).join(', ')})` : ''}`],
                ...(e.phase3_exploratory_estimate
                  ? [['Phase 3 exploratory estimate', `${fmtSigned(e.phase3_exploratory_estimate.absolute_risk_reduction)} (n = ${e.phase3_exploratory_estimate.n_episodes}, seed ${e.phase3_exploratory_estimate.seed}; ${e.phase3_exploratory_estimate.role})`] as [string, string]]
                  : []),
              ]} />
            </div>
          ))}
        </div>
      )
    }
    case 'alternatives':
      return null
    case 'decision':
      return (
        <div className="space-y-1.5">
          <div className="label-caps">No-intervention comparison</div>
          <KeyValue items={Object.entries(r.no_intervention.per_scenario).map(([s, v]) => [
            `${scenarioLabel(s)} baseline risk`, fmtRisk(v.baseline_mean_risk, 4),
          ])} />
          <p className="text-[11.5px] text-fg-subtle">No intervention has risk reduction 0 by definition; an action must beat it with a positive decision lower bound.</p>
        </div>
      )
    case 'causal_claim':
      return (
        <p className="text-[12px] text-fg-muted">
          Direct causal edge to failure_risk claimed: <span className="font-mono text-fg">{String(r.direct_edge_claimed)}</span>
        </p>
      )
    case 'validity':
      return (
        <KeyValue items={[
          ['validity', r.validity_warning],
          ['search scope', r.search_scope],
          ['evidence package run', r.evidence_package.run_id ?? '—'],
          ...Object.entries(r.evidence_package.model_specification ?? {}).map(([k, v]) => [k, v] as [string, string]),
          ['interval note', r.policy.envelope_note],
        ]} />
      )
    default:
      return null
  }
}

function SupplementaryDetail({ r }: { r: RecommendResponse }) {
  const sup = supplementaryEvidence(r)[0]
  if (!sup) return <p className="text-[12px] text-fg-subtle">No supplementary evidence (no action was selected).</p>
  const candidates = sup.phase2_candidate_relationships_from_variable ?? []
  return (
    <div className="space-y-2 text-[12px] text-fg-muted">
      <p className="text-fg-subtle">{sup.evidence_type} — context only, not used to rank actions.</p>
      {sup.pulse_total_effect_on_failure_risk && (
        <KeyValue items={Object.entries(sup.pulse_total_effect_on_failure_risk).map(([s, v]) => [
          `one-step pulse on ${sup.intervention_variable ?? 'variable'} · ${scenarioLabel(s)}`,
          v.sign ? `effect on failure_risk ${v.sign}, detected at ${v.detected_horizons.join(', ')} min` : 'no effect detected',
        ])} />
      )}
      {candidates.length > 0 && (
        <p>{candidates.length} Phase 2 candidate relationship{candidates.length === 1 ? '' : 's'} start at this variable; classifications:{' '}
          {Object.entries(candidates.reduce<Record<string, number>>((acc, c) => {
            acc[c.audit_classification] = (acc[c.audit_classification] ?? 0) + 1
            return acc
          }, {})).map(([k, n]) => `${k} ×${n}`).join(', ')}.</p>
      )}
    </div>
  )
}

export function ReasoningTrace({ r }: { r: RecommendResponse }) {
  const stages = groupTrace(r.reasoning_trace)
  const [open, setOpen] = useState<Set<number>>(() => new Set(stages.flatMap((s, i) => (s.kind === 'decision' ? [i] : []))))
  const allOpen = open.size === stages.length
  const toggle = (i: number) => setOpen((o) => {
    const n = new Set(o)
    if (n.has(i)) n.delete(i)
    else n.add(i)
    return n
  })
  return (
    <Panel title="Reasoning trace"
      subtitle="Generated by the backend's deterministic rules (reasoning_trace). Text is shown verbatim; no language model is involved."
      actions={<Button variant="ghost" className="px-2 py-1 text-[12px]" onClick={() => setOpen(allOpen ? new Set() : new Set(stages.map((_, i) => i)))}>
        {allOpen ? 'Collapse all' : 'Expand all'}
      </Button>}>
      <ol className="relative space-y-2" data-testid="reasoning-trace">
        {stages.map((s, i) => {
          const isOpen = open.has(i)
          return (
            <li key={i} className="rounded-md border border-ink-700 bg-ink-900/60">
              <button type="button" aria-expanded={isOpen} onClick={() => toggle(i)}
                className="flex w-full items-center gap-3 px-3.5 py-2.5 text-left hover:bg-ink-800/50">
                <span className="num flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-ink-600 text-[10.5px] text-fg-muted">{i + 1}</span>
                <span className="flex-1 text-[13px] font-medium text-fg">{s.title}</span>
                <span className="text-[11px] text-fg-subtle">{s.lines.length} line{s.lines.length === 1 ? '' : 's'}</span>
                <span aria-hidden className="text-fg-subtle">{isOpen ? '▾' : '▸'}</span>
              </button>
              {isOpen && (
                <div className="space-y-3 border-t border-ink-700 px-4 py-3 animate-fade-in">
                  <ul className="space-y-1.5">
                    {s.lines.map((l) => (
                      <li key={l.index} className="flex gap-2 text-[12.5px] leading-relaxed text-fg-muted">
                        {l.status && <span className="shrink-0 pt-0.5"><StatusBadge status={l.status} /></span>}
                        <span className="min-w-0 break-words">{l.text}</span>
                      </li>
                    ))}
                  </ul>
                  <StageDetail stage={s} r={r} />
                </div>
              )}
            </li>
          )
        })}
      </ol>
    </Panel>
  )
}
