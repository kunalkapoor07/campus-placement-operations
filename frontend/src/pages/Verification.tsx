import { useCallback } from 'react'
import type { ApplicationRow, Page } from '@/api/client'
import { useApi, useMeta, useSession } from '@/api/hooks'
import { ApplicationTable } from '@/components/ApplicationTable'
import { Button, EmptyState, ErrorState, Loading, PageHeader, Pagination, SearchField, SelectField } from '@/components/ui'
import { oneOf, useFilters } from '@/lib/params'

const VIEWS = [
  ['pending', 'All pending'],
  ['overdue', 'Overdue only'],
  ['needs_correction', 'Needs correction'],
] as const
const SORTS = [
  ['overdue', 'Overdue first'],
  ['oldest', 'Oldest first'],
  ['newest', 'Newest first'],
] as const

export function VerificationPage() {
  const { read, set, page } = useFilters()
  const { user } = useSession()
  const meta = useMeta()
  const view = oneOf(read('view'), VIEWS.map(([v]) => v), 'pending')
  const sort = oneOf(read('sort'), SORTS.map(([s]) => s), 'overdue')
  const search = read('search')
  const drive = read('drive')
  const reviewer = read('reviewer')
  const query = useApi<Page<ApplicationRow>>('/api/verification', {
    view, sort, search, drive, reviewer, page,
  })
  const onSearch = useCallback((value: string) => set({ search: value }), [set])
  const first = query.data?.items[0]
  const filtered = !!(search || drive || reviewer)

  return (
    <>
      <PageHeader
        title="Verification queue"
        action={
          <Button
            variant="primary"
            className="max-sm:w-full"
            disabled={!first}
            onClick={() => first && set({ application: String(first.id) }, { keepPage: true })}
          >
            {user?.role === 'reviewer' ? 'Review the first record' : 'Open the first record'}
          </Button>
        }
      >
        A review is overdue after more than two business days in the queue, counting Monday to
        Friday in India time. Public holidays are not excluded.
      </PageHeader>
      <div className="sheet">
        <div className="border-rule flex flex-wrap items-end gap-3 border-b p-4">
          <SearchField label="Search" placeholder="Student, drive, employer or APP number" value={search} onChange={onSearch} />
          <SelectField label="Show" className="max-sm:w-[calc(50%-0.375rem)]" value={view} options={VIEWS} onChange={(v) => set({ view: v })} />
          <SelectField label="Sort" className="max-sm:w-[calc(50%-0.375rem)]" value={sort} options={SORTS} onChange={(v) => set({ sort: v })} />
          <SelectField
            label="Drive"
            className="max-sm:w-[calc(50%-0.375rem)]"
            value={drive}
            options={[['', 'All drives'], ...(meta.data?.drives ?? []).map((d) => [d, d] as const)]}
            onChange={(v) => set({ drive: v })}
          />
          <SelectField
            label="Reviewer"
            className="max-sm:w-[calc(50%-0.375rem)]"
            value={reviewer}
            options={[
              ['', 'Anyone'],
              ['unassigned', 'Unassigned'],
              ...(meta.data?.reviewers ?? []).map((r) => [r, r] as const),
            ]}
            onChange={(v) => set({ reviewer: v })}
          />
        </div>
        {query.error ? (
          <div className="p-4">
            <ErrorState error={query.error} retry={() => void query.refetch()} />
          </div>
        ) : !query.data ? (
          <Loading label="Loading the queue" />
        ) : query.data.items.length === 0 ? (
          <EmptyState title={filtered ? 'Nothing matches these filters' : 'Nothing here right now'}>
            {filtered ? (
              <Button className="mt-3" onClick={() => set({ search: null, drive: null, reviewer: null })}>
                Clear filters
              </Button>
            ) : (
              'New and corrected applications appear here as they arrive.'
            )}
          </EmptyState>
        ) : (
          <div className={query.isPlaceholderData ? 'opacity-60' : ''}>
            <ApplicationTable rows={query.data.items} mode="queue" caption="Applications in the verification queue" />
            <Pagination
              page={page}
              pageSize={query.data.page_size}
              total={query.data.total}
              noun="applications"
              onPage={(next) => set({ page: String(next) }, { keepPage: true })}
            />
          </div>
        )}
      </div>
    </>
  )
}
