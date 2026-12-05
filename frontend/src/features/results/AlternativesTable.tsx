import { Fragment, useMemo, useState } from 'react'
import { ReliabilityBadge, StatusBadge } from '../../components/ui/badges'
import { IntervalLegend, IntervalStrip } from '../../components/ui/IntervalStrip'
import { Panel } from '../../components/ui/primitives'
import { cx } from '../../components/ui/tone'
import { buildRows, type TableRow } from '../../domain/alternatives'
import { fmtSigned } from '../../domain/format'
import { MODE_META, OBJECTIVE_LABEL, actionLabel, flagMeta, scenarioLabel, splitFlags } from '../../domain/meta'
import type { EvidenceCell, RecommendResponse } from '../../domain/types'

type SortKey = 'rank' | 'arr' | 'objective' | 'action'

function sortRows(rows: TableRow[], key: SortKey, asc: boolean): TableRow[] {
  const v = (row: TableRow): number | string =>
    key === 'rank' ? row.rank ?? Number.MAX_SAFE_INTEGER : key === 'arr' ? row.arr : key === 'objective' ? row.objective : row.action_id
  const out = [...rows].sort((a, b) => {
    const x = v(a)
    const y = v(b)
    const c = typeof x === 'string' && typeof y === 'string' ? x.localeCompare(y) : (x as number) - (y as number)
    return asc ? c : -c
  })
  return out
}

function SortHeader({ k, label, sort, onSort, align = 'left' }: {
  k: SortKey
  label: string
  sort: { key: SortKey; asc: boolean }
  onSort: (k: SortKey) => void
  align?: 'left' | 'right'
}) {
  const active = sort.key === k
  return (
    <th scope="col" aria-sort={active ? (sort.asc ? 'ascending' : 'descending') : 'none'}
      className={cx('py-2 pr-3 font-semibold', align === 'right' && 'text-right')}>
      <button type="button" onClick={() => onSort(k)} className={cx('inline-flex items-center gap-1 uppercase tracking-[0.14em] hover:text-fg', active && 'text-fg-muted')}>
        {label}<span aria-hidden className="text-[9px]">{active ? (sort.asc ? '▲' : '▼') : '↕'}</span>
      </button>
    </th>
  )
}

function CellDetail({ cells }: { cells: EvidenceCell[] }) {
  if (cells.length === 0) return <p className="text-[12px] text-fg-subtle">No per-scenario cells (baseline option).</p>
  const lo = Math.min(0, ...cells.map((c) => c.decision_lower))
  const hi = Math.max(0, ...cells.map((c) => c.decision_upper))
  return (
    <div className="space-y-2">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[720px] text-left text-[11.5px]">
          <thead className="text-fg-subtle">
            <tr>
              <th scope="col" className="py-1 pr-3 font-medium">Scenario</th>
              <th scope="col" className="py-1 pr-3 font-medium">Status</th>
              <th scope="col" className="py-1 pr-3 font-medium">Interval (shared axis)</th>
              <th scope="col" className="py-1 pr-3 text-right font-medium">ARR</th>
              <th scope="col" className="py-1 pr-3 text-right font-medium">Decision LB</th>
              <th scope="col" className="py-1 pr-3 text-right font-medium">n</th>
              <th scope="col" className="py-1 pr-3 font-medium">Stage · seed</th>
              <th scope="col" className="py-1 font-medium">Flags</th>
            </tr>
          </thead>
          <tbody>
            {cells.map((c) => (
              <tr key={c.scenario} className="border-t border-ink-700/50">
                <td className="py-1.5 pr-3 text-fg">{scenarioLabel(c.scenario)}</td>
                <td className="py-1.5 pr-3"><StatusBadge status={c.status} /></td>
                <td className="py-1.5 pr-3">
                  <IntervalStrip width={180} height={22} domain={[lo, hi]}
                    v={{ estimate: c.mean, envelopeLow: c.conservative_lower, envelopeHigh: c.conservative_upper, decisionLow: c.decision_lower, decisionHigh: c.decision_upper }} />
                </td>
                <td className="num py-1.5 pr-3 text-right text-fg">{fmtSigned(c.mean)}</td>
                <td className="num py-1.5 pr-3 text-right text-fg">{fmtSigned(c.decision_lower)}</td>
                <td className="num py-1.5 pr-3 text-right text-fg-muted">{c.n_episodes}</td>
                <td className="num py-1.5 pr-3 text-fg-muted">{c.evidence_stage} · {c.seed}</td>
                <td className="py-1.5 text-fg-muted">{splitFlags(c.reliability_flags).map((f) => flagMeta(f).label).join(', ') || '—'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <IntervalLegend />
    </div>
  )
}

export function AlternativesTable({ r }: { r: RecommendResponse }) {
  const [sort, setSort] = useState<{ key: SortKey; asc: boolean }>({ key: 'rank', asc: true })
  const [open, setOpen] = useState<string | null>(null)
  const rows = useMemo(() => sortRows(buildRows(r), sort.key, sort.asc), [r, sort])
  const onSort = (k: SortKey) => setSort((s) => ({ key: k, asc: s.key === k ? !s.asc : k === 'rank' || k === 'action' }))
  const mode = MODE_META[r.scenario_mode]
  return (
    <Panel title="Ranked alternatives" subtitle={`All tested actions and the no-intervention baseline. Ranked by ${(OBJECTIVE_LABEL[r.objective_name] ?? r.objective_name).toLowerCase()}. Select a row for per-scenario evidence.`}>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[900px] text-left text-[12.5px]" data-testid="alternatives-table">
          <thead className="label-caps">
            <tr className="border-b border-ink-700">
              <SortHeader k="rank" label="Rank" sort={sort} onSort={onSort} />
              <SortHeader k="action" label="Action" sort={sort} onSort={onSort} />
              <th scope="col" className="py-2 pr-3 font-semibold">Status</th>
              <SortHeader k="arr" label={mode.estimateLabel} sort={sort} onSort={onSort} align="right" />
              <SortHeader k="objective" label="Decision LB" sort={sort} onSort={onSort} align="right" />
              <th scope="col" className="py-2 pr-3 font-semibold">Reliability</th>
              <th scope="col" className="py-2 pr-3 font-semibold">Harm evidence</th>
              <th scope="col" className="py-2 font-semibold">Reason</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const harmful = row.status === 'REJECTED_HARMFUL'
              const isOpen = open === row.action_id
              // the API lists confidently harmful scenarios in both lists; show each scenario once, under its strongest label
              const onlyPossible = row.possiblyHarmful.filter((x) => !row.harmful.includes(x))
              return (
                <Fragment key={row.action_id}>
                  <tr
                    data-testid={`alt-row-${row.action_id}`}
                    data-status={row.status}
                    className={cx('border-b border-ink-700/60 align-top transition-colors hover:bg-ink-800/60',
                      row.selected && 'bg-accent/[0.06]', harmful && 'bg-harm/[0.05]')}
                  >
                    <td className={cx('num py-2 pr-3 pl-2 text-fg-muted', harmful ? 'border-l-2 border-harm' : row.selected ? 'border-l-2 border-accent' : 'border-l-2 border-transparent')}>
                      {row.rank ?? '—'}
                    </td>
                    <td className="py-2 pr-3">
                      <button type="button" aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : row.action_id)}
                        className="text-left hover:text-accent">
                        <span className={cx('block', harmful ? 'text-harm' : 'text-fg')}>
                          <span aria-hidden className="mr-1 inline-block w-3 text-fg-subtle">{isOpen ? '▾' : '▸'}</span>
                          {actionLabel(row.action_id)}
                          {row.selected && <span className="ml-2 text-[10.5px] font-semibold uppercase tracking-wider text-accent">selected</span>}
                        </span>
                        <span className="ml-4 block font-mono text-[10.5px] text-fg-subtle">{row.action_id}</span>
                      </button>
                    </td>
                    <td className="py-2 pr-3"><StatusBadge status={row.status} /></td>
                    <td className={cx('num py-2 pr-3 text-right', row.arr < 0 ? 'text-harm' : 'text-fg')}>{fmtSigned(row.arr)}</td>
                    <td className={cx('num py-2 pr-3 text-right', row.objective > 0 ? 'text-fg' : 'text-fg-muted')}>{fmtSigned(row.objective)}</td>
                    <td className="py-2 pr-3">{row.reliability ? <ReliabilityBadge reliability={row.reliability} /> : <span className="text-fg-subtle">—</span>}</td>
                    <td className="min-w-[150px] py-2 pr-3 text-[11.5px] leading-snug">
                      {row.harmful.length === 0 && onlyPossible.length === 0 && <span className="text-fg-subtle">none</span>}
                      {row.harmful.length > 0 && <div className="text-harm" data-testid="harmful-in">harmful in {row.harmful.map(scenarioLabel).join(', ')}</div>}
                      {onlyPossible.length > 0 && <div className="text-warn">possibly harmful in {onlyPossible.map(scenarioLabel).join(', ')}</div>}
                    </td>
                    <td className="min-w-[220px] py-2 text-[12px] leading-snug text-fg-muted">{row.reason}</td>
                  </tr>
                  {isOpen && (
                    <tr className="border-b border-ink-700/60 bg-ink-900/70">
                      <td colSpan={8} className="px-4 py-3"><CellDetail cells={row.cells} /></td>
                    </tr>
                  )}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-[11.5px] text-fg-subtle">
        <span className="text-harm">Red</span> rows are rejected because the conservative upper bound of their risk reduction is below zero
        (the action confidently raises modelled risk). Grey statuses mean low or unresolved benefit, not harm.
        ARR and decision lower bounds are differences in failure probability, not percentages.
      </p>
    </Panel>
  )
}
