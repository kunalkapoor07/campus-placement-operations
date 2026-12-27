import { ArrowRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { type Overview, withQuery } from '@/api/client'
import { useApi, useMeta, useSession } from '@/api/hooks'
import { ApplicationTable } from '@/components/ApplicationTable'
import { FunnelChart, TurnaroundChart } from '@/components/charts'
import { DemoGuide } from '@/components/DemoGuide'
import { PeriodFilter, usePeriod } from '@/components/PeriodFilter'
import { buttonClass, EmptyState, ErrorState, Loading, PageHeader, Section } from '@/components/ui'
import { formatCount, formatDay, formatDayYear, formatDays, formatMoment, hoursToDays, plural } from '@/lib/format'

function Kpi({
  label,
  value,
  unit,
  scope,
  to,
  alert = false,
}: {
  label: string
  value: number
  unit: string
  scope: string
  to: string
  alert?: boolean
}) {
  return (
    <Link
      to={to}
      className="group bg-sheet hover:bg-well focus-visible:relative focus-visible:z-10 flex flex-col p-4 sm:p-5"
    >
      <span className="flex items-center justify-between gap-2 text-sm font-semibold">
        {label}
        <ArrowRight aria-hidden className="text-accent size-4 transition-transform group-hover:translate-x-0.5" />
      </span>
      <span className={`mt-1 text-[2.25rem] leading-none font-bold ${alert ? 'text-red-ink' : ''}`}>
        {formatCount(value)}
      </span>
      <span className="text-ink-soft mt-2 text-xs">
        {unit}
        <br />
        {scope}
      </span>
    </Link>
  )
}

const STEPS = [
  ['Import', 'Check a CSV, then save the valid rows', '/imports'],
  ['Verify', 'Review each record within two business days', '/verification'],
  ['Track', 'Move applications from shortlist to offer', '/drives'],
  ['Report', 'Measure the funnel and review speed', '/reports'],
] as const

function Workflow() {
  return (
    <ol className="border-rule mb-6 grid grid-cols-2 gap-x-6 gap-y-3 border-y py-4 xl:grid-cols-4">
      {STEPS.map(([title, text, to], index) => (
        <li key={to} className="flex gap-3 text-sm">
          <span aria-hidden className="text-accent text-lg leading-snug font-bold tabular-nums">
            {index + 1}
          </span>
          <span>
            <Link to={to} className="link">
              {title}
            </Link>
            <span className="text-ink-soft block max-sm:hidden">{text}</span>
          </span>
        </li>
      ))}
    </ol>
  )
}

function Body({ data }: { data: Overview }) {
  const asOf = `as of ${formatMoment(data.as_of)}`
  const period = `${formatDay(data.start)} to ${formatDayYear(data.end)}`
  const range = { from: data.start, to: data.end }
  const median = data.turnaround.median_hours
  return (
    <div className="space-y-9">
      <div className="border-rule bg-rule grid grid-cols-2 gap-px overflow-hidden rounded-lg border xl:grid-cols-4">
        <Kpi label="Pending verification" value={data.pending_verification} unit="applications" scope={asOf} to="/verification" />
        <Kpi label="Overdue reviews" value={data.overdue_reviews} unit="over 2 business days" scope={asOf} to="/verification?view=overdue" alert={data.overdue_reviews > 0} />
        <Kpi label="Upcoming drives" value={data.upcoming_drives} unit="drives still to be held" scope={asOf} to="/drives?status=upcoming&sort=date_asc" />
        <Kpi label="Offers issued" value={data.offers_in_period} unit="offers in the period" scope={period} to={`${withQuery('/reports', range)}#offers`} />
      </div>

      <div className="grid gap-x-8 gap-y-9 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Section
          title="Needs review now"
          note="Overdue first, then the soonest drive."
          aside={<Link className="link text-sm" to="/verification">See all {formatCount(data.pending_verification)}</Link>}
        >
          <div className="sheet">
            {data.queue.length ? (
              <ApplicationTable rows={data.queue} mode="queue" compact caption="Applications that need review first" />
            ) : (
              <EmptyState title="The queue is clear">No applications are waiting for review.</EmptyState>
            )}
          </div>
        </Section>
        <Section
          title="Upcoming deadlines"
          note="When applications close, soonest first."
          aside={<Link className="link text-sm" to="/drives?status=open&sort=date_asc">See open drives</Link>}
        >
          {data.deadlines.length ? (
            <ul className="sheet divide-rule divide-y">
              {data.deadlines.map((drive) => (
                <li key={drive.code} className="flex items-start justify-between gap-4 px-4 py-3 text-sm">
                  <div className="min-w-0">
                    <Link className="link" to={`/drives/${drive.code}`}>
                      {drive.employer}
                    </Link>
                    <p className="text-ink-soft text-xs">
                      {drive.role_title}, {plural(drive.application_count, 'application')}
                    </p>
                  </div>
                  <p className="shrink-0 text-right font-semibold tabular-nums">
                    {formatMoment(drive.application_deadline)}
                  </p>
                </li>
              ))}
            </ul>
          ) : (
            <div className="sheet">
              <EmptyState title="No open deadlines">Every drive has closed for applications.</EmptyState>
            </div>
          )}
        </Section>
      </div>

      <div className="grid gap-x-8 gap-y-9 xl:grid-cols-2">
        <Section
          title="Application funnel"
          note={`Applications submitted ${period}, and how far they have got.`}
          aside={<Link className="link text-sm" to={`${withQuery('/reports', range)}#funnel`}>Open report</Link>}
        >
          <div className="sheet">
            <FunnelChart report={data.funnel} />
          </div>
        </Section>
        <Section
          title="Review turnaround"
          note={
            median === null
              ? `Weekly median, ${period}.`
              : `Weekly median. For the whole period it is ${formatDays(hoursToDays(median))} business days across ${plural(data.turnaround.decisions, 'decision')}.`
          }
          aside={<Link className="link text-sm" to={`${withQuery('/reports', range)}#turnaround`}>Open report</Link>}
        >
          <div className="sheet">
            <TurnaroundChart report={data.turnaround} />
          </div>
        </Section>
      </div>
    </div>
  )
}

export function OverviewPage() {
  const meta = useMeta()
  const { user } = useSession()
  const { from, to } = usePeriod(meta.data)
  const overview = useApi<Overview>('/api/overview', { from, to })
  return (
    <>
      <PageHeader
        title="Overview"
        action={
          user ? (
            <Link to="/verification" className={buttonClass('primary', 'max-sm:w-full')}>
              Open verification queue
            </Link>
          ) : (
            meta.data && <DemoGuide meta={meta.data} />
          )
        }
      >
        {user
          ? 'What needs attention today, and how the season is going.'
          : 'How a placement office takes applications from a spreadsheet to an offer, shown with fictional data.'}
      </PageHeader>
      {!user && <Workflow />}
      {meta.data && (
        <div className="mb-5 flex flex-wrap items-end gap-3">
          <PeriodFilter meta={meta.data} />
          <p className="text-ink-soft pb-2 text-sm">Applies to offers, funnel and turnaround.</p>
        </div>
      )}
      {overview.error ? (
        <ErrorState error={overview.error} retry={() => void overview.refetch()} />
      ) : overview.data ? (
        <div className={overview.isPlaceholderData ? 'opacity-60 transition-opacity' : ''}>
          <Body data={overview.data} />
        </div>
      ) : (
        <div className="sheet">
          <Loading label="Loading overview" rows={8} />
        </div>
      )}
    </>
  )
}
