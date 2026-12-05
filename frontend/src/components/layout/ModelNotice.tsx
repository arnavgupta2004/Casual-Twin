export const MODEL_NOTICE =
  'All intervention effects shown are conditional on the synthetic structural causal model. They are not real-equipment safety certifications.'

export function ModelNotice({ compact = false }: { compact?: boolean }) {
  return (
    <div role="note" className={compact
      ? 'text-[11.5px] leading-relaxed text-fg-subtle'
      : 'flex items-start gap-3 rounded-md border border-warn/30 bg-warn/[0.06] px-4 py-3 text-[12.5px] leading-relaxed text-fg-muted'}>
      {!compact && (
        <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden className="mt-0.5 shrink-0 text-warn">
          <path d="M8 1.5 15 14H1L8 1.5Z" fill="none" stroke="currentColor" strokeWidth="1.3" />
          <path d="M8 6v3.5M8 11.3v.2" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
        </svg>
      )}
      <span><span className="font-semibold text-warn">Scientific-model notice. </span>{MODEL_NOTICE}</span>
    </div>
  )
}
