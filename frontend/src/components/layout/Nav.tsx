import { PAGES, type PageId } from './routes'
import { cx } from '../ui/tone'

export function Nav({ page, onNavigate }: { page: PageId; onNavigate: (p: PageId) => void }) {
  return (
    <nav aria-label="Console sections" className="border-b border-ink-700 bg-ink-900/70">
      <div className="mx-auto flex max-w-[1440px] gap-1 overflow-x-auto px-3 sm:px-5">
        {PAGES.map((p) => (
          <a
            key={p.id}
            href={`#/${p.id}`}
            onClick={(e) => { e.preventDefault(); onNavigate(p.id) }}
            aria-current={page === p.id ? 'page' : undefined}
            className={cx(
              'relative whitespace-nowrap px-3 py-2.5 text-[13px] transition-colors',
              page === p.id ? 'text-fg' : 'text-fg-muted hover:text-fg',
            )}
          >
            {p.label}
            {page === p.id && <span className="absolute inset-x-3 -bottom-px h-0.5 rounded bg-accent" />}
          </a>
        ))}
      </div>
    </nav>
  )
}
