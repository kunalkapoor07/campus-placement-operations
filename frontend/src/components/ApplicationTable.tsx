import type { ApplicationRow } from '@/api/client'
import { formatDays, formatMoment } from '@/lib/format'
import { useFilters } from '@/lib/params'
import { Button, StatusBadge } from './ui'

function Age({ row }: { row: ApplicationRow }) {
  if (row.age_business_days === null) return <span className="text-ink-soft">Not in queue</span>
  return (
    <span className={row.overdue ? 'text-red-ink font-semibold' : ''}>
      {formatDays(row.age_business_days)} <span className="md:hidden">business </span>days
    </span>
  )
}

/**
 * On phones each row keeps the student, status and action; drive and age fold under the ID.
 * The remaining columns are one tap away in the record itself.
 */
export function ApplicationTable({
  rows,
  caption,
  mode,
  compact = false,
}: {
  rows: ApplicationRow[]
  caption: string
  mode: 'queue' | 'drive'
  compact?: boolean
}) {
  const { set } = useFilters()
  const queue = mode === 'queue'
  const wide = compact ? 'max-2xl:hidden' : 'max-xl:hidden'
  return (
    <table className="data-table">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Student</th>
          {queue && <th scope="col" className="max-md:hidden">Drive</th>}
          <th scope="col">Status</th>
          <th scope="col" className={compact ? 'hidden' : 'max-lg:hidden'}>Submitted</th>
          <th scope="col" className={queue ? 'max-md:hidden' : 'max-lg:hidden'}>Business days in queue</th>
          <th scope="col" className={wide}>Reviewer</th>
          <th scope="col">
            <span className="sr-only">Action</span>
          </th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id} className="hover:bg-paper">
            <th scope="row">
              <span className="block font-semibold whitespace-nowrap tabular-nums">{row.student}</span>
              <span className="text-ink-soft block text-xs whitespace-nowrap">{row.reference}</span>
              {queue && (
                <span className="text-ink-soft mt-1 block text-xs md:hidden">
                  {row.drive}, {row.employer}
                  <br />
                  <Age row={row} />
                </span>
              )}
            </th>
            {queue && (
              <td className="max-md:hidden">
                <span className="block">{row.employer}</span>
                <span className="text-ink-soft block text-xs">
                  {row.drive}, {row.role_title}
                </span>
              </td>
            )}
            <td>
              <StatusBadge row={row} />
            </td>
            <td className={`whitespace-nowrap tabular-nums ${compact ? 'hidden' : 'max-lg:hidden'}`}>{formatMoment(row.submitted_at)}</td>
            <td className={`whitespace-nowrap tabular-nums ${queue ? 'max-md:hidden' : 'max-lg:hidden'}`}>
              <Age row={row} />
            </td>
            <td className={wide}>{row.reviewer ?? <span className="text-ink-soft">Unassigned</span>}</td>
            <td className="text-right max-sm:pl-0!">
              <Button
                className="px-3!"
                aria-label={`Open ${row.reference}, ${row.student}`}
                onClick={() => set({ application: String(row.id) }, { keepPage: true })}
              >
                Open
              </Button>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
