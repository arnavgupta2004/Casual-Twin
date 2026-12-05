import { useEffect, useState } from 'react'

export const PAGES = [
  { id: 'overview', label: 'Overview' },
  { id: 'console', label: 'Decision Console' },
  { id: 'sensitivity', label: 'Policy Sandbox' },
  { id: 'telemetry', label: 'Telemetry' },
  { id: 'methodology', label: 'Evidence & Methodology' },
] as const
export type PageId = (typeof PAGES)[number]['id']

function readHash(): PageId {
  const h = window.location.hash.replace(/^#\/?/, '')
  return (PAGES.find((p) => p.id === h)?.id ?? 'overview')
}

export function useHashRoute(): [PageId, (p: PageId) => void] {
  const [page, setPage] = useState<PageId>(readHash)
  useEffect(() => {
    const on = () => setPage(readHash())
    window.addEventListener('hashchange', on)
    return () => window.removeEventListener('hashchange', on)
  }, [])
  const go = (p: PageId) => {
    if (readHash() !== p) window.location.hash = `/${p}`
    setPage(p)
    window.scrollTo({ top: 0 })
  }
  return [page, go]
}
