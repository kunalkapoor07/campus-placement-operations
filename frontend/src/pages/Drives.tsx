import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import type { DriveRow, Page } from '@/api/client'
import { useApi, useSession } from '@/api/hooks'
import { buttonClass, DriveBadge, EmptyState, ErrorState, Loading, PageHeader, Pagination, SearchField, SelectField } from '@/components/ui'
import { formatCount, formatDayYear, formatMoment } from '@/lib/format'
import { oneOf, useFilters } from '@/lib/params'

const STATUSES = [
  ['all', 'All drives'],
  ['upcoming', 'Upcoming'],
  ['open', 'Open for applications'],
  ['closed', 'Applications closed'],
  ['completed', 'Completed'],
] as const
const SORTS = [
  ['date_desc', 'Latest drive date'],
  ['date_asc', 'Earliest drive date'],
  ['applications', 'Most applications'],
] as const

export function DrivesPage() {
  const { read, set, page } = useFilters()
  const { user } = useSession()
  const status = oneOf(read('status'), STATUSES.map(([s]) => s), 'all')
  const sort = oneOf(read('sort'), SORTS.map(([s]) => s), 'date_desc')
  const search = read('search')
  const query = useApi<Page<DriveRow>>('/api/drives', { status, sort, search, page })
  const onSearch = useCallback((value: string) => set({ search: value }), [set])

  return (
    <>
      <PageHeader
        title="Drives"
        action={
          <Link to="/imports" className={buttonClass('primary', 'max-sm:w-full')}>
            {user?.role === 'coordinator' ? 'Import applications' : 'Try a sample import'}
          </Link>
        }
      >
        Each drive is one fictional employer hiring for one role.
      </PageHeader>
      <div className="sheet">
        <div className="border-rule flex flex-wrap items-end gap-3 border-b p-4">
          <SearchField label="Search" placeholder="Drive ID, employer or role" value={search} onChange={onSearch} />
          <SelectField label="Status" className="max-sm:w-[calc(50%-0.375rem)]" value={status} options={STATUSES} onChange={(v) => set({ status: v })} />
          <SelectField label="Sort" className="max-sm:w-[calc(50%-0.375rem)]" value={sort} options={SORTS} onChange={(v) => set({ sort: v })} />
        </div>
        {query.error ? (
          <div className="p-4">
            <ErrorState error={query.error} retry={() => void query.refetch()} />
          </div>
        ) : !query.data ? (
          <Loading label="Loading drives" />
        ) : query.data.items.length === 0 ? (
          <EmptyState title="No drives match">Try another status or a shorter search.</EmptyState>
        ) : (
          <div className={query.isPlaceholderData ? 'opacity-60' : ''}>
            <table className="data-table">
              <caption className="sr-only">Placement drives</caption>
              <thead>
                <tr>
                  <th scope="col">Drive</th>
                  <th scope="col">Status</th>
                  <th scope="col" className="max-md:hidden">Drive date</th>
                  <th scope="col" className="max-xl:hidden">Applications close</th>
                  <th scope="col" className="max-lg:hidden">Next milestone</th>
                  <th scope="col" className="num">
                    <span className="sm:hidden">Apps</span>
                    <span className="max-sm:hidden">Applications</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {query.data.items.map((drive) => (
                  <tr key={drive.code} className="hover:bg-paper">
                    <th scope="row">
                      <Link className="link" to={`/drives/${drive.code}`}>
                        {drive.role_title}
                      </Link>
                      <span className="block">{drive.employer}</span>
                      <span className="text-ink-soft block text-xs">
                        {drive.code}
                        <span className="md:hidden">, {drive.next_milestone}</span>
                      </span>
                    </th>
                    <td><DriveBadge status={drive.status} /></td>
                    <td className="tabular-nums max-md:hidden">{formatDayYear(drive.drive_date)}</td>
                    <td className="tabular-nums max-xl:hidden">{formatMoment(drive.application_deadline)}</td>
                    <td className="max-lg:hidden">{drive.next_milestone}</td>
                    <td className="num">
                      <span className="font-semibold">{formatCount(drive.application_count)}</span>
                      {drive.pending_count > 0 && (
                        <span className="text-ink-soft block text-xs">
                          {formatCount(drive.pending_count)} to verify
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Pagination
              page={page}
              pageSize={query.data.page_size}
              total={query.data.total}
              noun="drives"
              onPage={(next) => set({ page: String(next) }, { keepPage: true })}
            />
          </div>
        )}
      </div>
    </>
  )
}
