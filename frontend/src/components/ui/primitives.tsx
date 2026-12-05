import type { Tone } from '../../domain/meta'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { TONE_CLASSES, cx } from './tone'

export function Panel({ title, subtitle, actions, children, className, id }: {
  title?: ReactNode
  subtitle?: ReactNode
  actions?: ReactNode
  children: ReactNode
  className?: string
  id?: string
}) {
  return (
    <section id={id} className={cx('panel animate-rise', className)} aria-label={typeof title === 'string' ? title : undefined}>
      {(title || actions) && (
        <header className="flex flex-wrap items-start justify-between gap-3 border-b border-ink-700/80 px-5 py-3.5">
          <div className="min-w-0">
            {title && <h2 className="text-[13px] font-semibold tracking-wide text-fg">{title}</h2>}
            {subtitle && <p className="mt-0.5 text-xs text-fg-muted">{subtitle}</p>}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      <div className="px-5 py-4">{children}</div>
    </section>
  )
}

export function Badge({ tone = 'neutral', children, className, title }: {
  tone?: Tone
  children: ReactNode
  className?: string
  title?: string
}) {
  const t = TONE_CLASSES[tone]
  return (
    <span title={title} className={cx('inline-flex items-center gap-1.5 whitespace-nowrap rounded border px-1.5 py-0.5 text-[11px] font-medium', t.text, t.bg, t.border, className)}>
      <span aria-hidden className={cx('h-1.5 w-1.5 rounded-full', t.dot)} />
      {children}
    </span>
  )
}

export function Stat({ label, value, hint, tone, mono = true }: {
  label: ReactNode
  value: ReactNode
  hint?: ReactNode
  tone?: Tone
  mono?: boolean
}) {
  return (
    <div className="min-w-0">
      <div className="label-caps">{label}</div>
      <div className={cx('mt-1 text-lg leading-tight', mono && 'num', tone ? TONE_CLASSES[tone].text : 'text-fg')}>{value}</div>
      {hint && <div className="mt-0.5 text-[11.5px] text-fg-subtle">{hint}</div>}
    </div>
  )
}

type ButtonVariant = 'primary' | 'secondary' | 'ghost'

export function Button({ variant = 'secondary', className, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: ButtonVariant
}) {
  const styles: Record<ButtonVariant, string> = {
    primary: 'bg-accent text-ink-950 hover:bg-signal disabled:bg-ink-600 disabled:text-fg-subtle',
    secondary: 'border border-ink-600 bg-ink-800 text-fg hover:border-ink-500 hover:bg-ink-750 disabled:text-fg-subtle',
    ghost: 'text-fg-muted hover:text-fg hover:bg-ink-750 disabled:text-fg-subtle',
  }
  return (
    <button
      type="button"
      className={cx('inline-flex items-center justify-center gap-2 rounded-md px-3.5 py-2 text-[13px] font-medium transition-colors disabled:cursor-not-allowed', styles[variant], className)}
      {...rest}
    >
      {children}
    </button>
  )
}

/** Shown only while a real request is in flight. */
export function Spinner({ label }: { label: string }) {
  return (
    <span role="status" className="inline-flex items-center gap-2 text-xs text-fg-muted">
      <span aria-hidden className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-ink-600 border-t-accent" />
      {label}
    </span>
  )
}

export function Callout({ tone = 'info', title, children, className }: {
  tone?: Tone
  title?: ReactNode
  children: ReactNode
  className?: string
}) {
  const t = TONE_CLASSES[tone]
  return (
    <div className={cx('rounded-md border px-3.5 py-2.5 text-[12.5px] leading-relaxed', t.border, t.bg, className)}>
      {title && <div className={cx('mb-0.5 font-semibold', t.text)}>{title}</div>}
      <div className="text-fg-muted">{children}</div>
    </div>
  )
}

export function KeyValue({ items }: { items: [ReactNode, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-[12.5px]">
      {items.map(([k, v], i) => (
        <div key={i} className="contents">
          <dt className="text-fg-subtle">{k}</dt>
          <dd className="num min-w-0 break-words text-fg">{v}</dd>
        </div>
      ))}
    </dl>
  )
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-ink-600 px-6 py-12 text-center">
      <div className="text-sm font-medium text-fg">{title}</div>
      {children && <div className="mt-1.5 max-w-md text-[12.5px] leading-relaxed text-fg-muted">{children}</div>}
    </div>
  )
}
