import { useRef } from 'react'

/**
 * A dialog normally hands focus back to its trigger. When a link inside it changed the page,
 * the new page's heading is the right place instead.
 */
export function useNavigatingDialog() {
  const navigated = useRef(false)
  return {
    markNavigated: () => {
      navigated.current = true
    },
    onCloseAutoFocus: (event: Event) => {
      if (!navigated.current) return
      navigated.current = false
      event.preventDefault()
      document.querySelector<HTMLElement>('main h1')?.focus({ preventScroll: true })
    },
  }
}
