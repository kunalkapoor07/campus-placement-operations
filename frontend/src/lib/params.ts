import { useCallback } from 'react'
import { useSearchParams } from 'react-router-dom'

/** Filters live in the URL, so every view can be linked, reloaded and stepped back through. */
export function useFilters() {
  const [params, setParams] = useSearchParams()
  const set = useCallback(
    (changes: Record<string, string | null>, options?: { keepPage?: boolean }) => {
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          if (!options?.keepPage) next.delete('page')
          for (const [key, value] of Object.entries(changes)) {
            if (value) next.set(key, value)
            else next.delete(key)
          }
          return next
        },
        { replace: !('application' in changes) },
      )
    },
    [setParams],
  )
  const read = (key: string) => params.get(key) ?? ''
  const page = Math.max(1, Number.parseInt(read('page'), 10) || 1)
  return { params, read, set, page }
}

export function oneOf<T extends string>(value: string, allowed: readonly T[], fallback: T): T {
  return (allowed as readonly string[]).includes(value) ? (value as T) : fallback
}
