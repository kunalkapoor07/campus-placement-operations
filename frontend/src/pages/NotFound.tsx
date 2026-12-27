import { Link } from 'react-router-dom'
import { buttonClass, PageHeader } from '@/components/ui'

export function NotFoundPage() {
  return (
    <>
      <PageHeader title="Page not found">
        The address may be mistyped, or the page may have moved.
      </PageHeader>
      <Link to="/" className={buttonClass('primary')}>
        Go to the overview
      </Link>
    </>
  )
}
