import { ArrowLeft } from 'lucide-react'
import { useCallback } from 'react'
import { Link, useParams } from 'react-router-dom'
import type { ApplicationRow, DriveDetail, Page, Stage } from '@/api/client'
import { useApi } from '@/api/hooks'
import { ApplicationTable } from '@/components/ApplicationTable'
import { buttonClass, DriveBadge, EmptyState, ErrorState, Loading, PageHeader, Pagination, SearchField, Section } from '@/components/ui'
import { formatCount, formatDayYear, formatMoment, STAGE_LABEL } from '@/lib/format'
import { oneOf, useFilters } from '@/lib/params'

const STAGES = Object.keys(STAGE_LABEL) as Stage[]

export function DriveDetailPage() {
  const { code = '' } = useParams()
  const { read, set, page } = useFilters()
  const stage = oneOf<Stage | ''>(read('stage'), STAGES, '')
  const search = read('search')
  const base = `/api/drives/${encodeURIComponent(code)}`
  const drive = useApi<DriveDetail>(base)
  const list = useApi<Page<ApplicationRow>>(`${base}/applications`, { stage, search, page })
  const onSearch = useCallback((value: string) => set({ search: value }), [set])

  const back = (
    <Link to="/drives" className="link mb-2 inline-flex items-center gap-1 text-sm">
      <ArrowLeft aria-hidden className="size-4" /> All drives
    </Link>
  )
  if (drive.error) {
    return (
      <>
        {back}
        <PageHeader title="Drive" />
        <ErrorState error={drive.error} />
      </>
    )
  }
  if (!drive.data) {
    return (
      <>
        {back}
        <PageHeader title="Drive" />
        <div className="sheet"><Loading label="Loading drive" /></div>
      </>
    )
  }
  const d = drive.data
  const counts = [['', 'All', d.application_count] as const, ...d.stage_counts.map((s) => [s.stage, STAGE_LABEL[s.stage], s.count] as const)]
  return (
    <>
      {back}
      <PageHeader
        title={d.role_title}
        action={
          d.pending_count > 0 ? (
            <Link to={`/verification?drive=${d.code}`} className={buttonClass('primary', 'max-sm:w-full')}>
              Review {formatCount(d.pending_count)} pending
            </Link>
          ) : (
            <Link to={`/reports?drive=${d.code}`} className={buttonClass('primary', 'max-sm:w-full')}>
              Open drive report
            </Link>
          )
        }
      >
        {d.employer}, {d.sector}
      </PageHeader>
      <dl className="border-rule mb-8 grid grid-cols-2 gap-x-6 gap-y-4 border-y py-4 text-sm lg:grid-cols-5">
        {[
          ['Status', <DriveBadge key="s" status={d.status} />],
          ['Next milestone', d.next_milestone],
          ['Drive date', formatDayYear(d.drive_date)],
          ['Applications close', formatMoment(d.application_deadline)],
          ['Drive ID', d.code],
        ].map(([term, value]) => (
          <div key={String(term)}>
            <dt className="text-ink-soft mb-0.5 text-xs">{term}</dt>
            <dd className="font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <Section title="Applications" note="Choose a stage to filter. Open a row to see its stage history.">
        <div className="sheet">
          <div className="border-rule space-y-4 border-b p-4">
            <div role="group" aria-label="Filter by current stage" className="flex flex-wrap gap-2">
              {counts.map(([key, label, count]) => (
                <button
                  key={key}
                  type="button"
                  aria-pressed={stage === key}
                  onClick={() => set({ stage: key })}
                  className={`min-h-9 rounded-md border px-3 text-sm ${
                    stage === key
                      ? 'bg-ink border-ink text-white'
                      : 'border-rule-strong hover:bg-well'
                  }`}
                >
                  {label} <span className="font-bold tabular-nums">{formatCount(count)}</span>
                </button>
              ))}
            </div>
            <div className="flex">
              <SearchField label="Search" placeholder="Student ID or APP number" value={search} onChange={onSearch} />
            </div>
          </div>
          {list.error ? (
            <div className="p-4"><ErrorState error={list.error} retry={() => void list.refetch()} /></div>
          ) : !list.data ? (
            <Loading label="Loading applications" />
          ) : list.data.items.length === 0 ? (
            d.application_count === 0 ? (
              <EmptyState title="No applications yet">
                Applications close {formatMoment(d.application_deadline)}. They appear here once
                imported.
              </EmptyState>
            ) : (
              <EmptyState title="No applications match">Choose another stage or clear the search.</EmptyState>
            )
          ) : (
            <div className={list.isPlaceholderData ? 'opacity-60' : ''}>
              <ApplicationTable rows={list.data.items} mode="drive" caption={`Applications for ${d.code}`} />
              <Pagination
                page={page}
                pageSize={list.data.page_size}
                total={list.data.total}
                noun="applications"
                onPage={(next) => set({ page: String(next) }, { keepPage: true })}
              />
            </div>
          )}
        </div>
      </Section>
    </>
  )
}
