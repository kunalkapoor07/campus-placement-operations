import { Download } from 'lucide-react'
import { DropdownMenu } from 'radix-ui'
import { useEffect } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { type Query, type ReportBundle, withQuery } from '@/api/client'
import { useApi, useMeta } from '@/api/hooks'
import { BacklogChart, FunnelChart, TurnaroundChart } from '@/components/charts'
import { PeriodFilter, usePeriod } from '@/components/PeriodFilter'
import { Button, buttonClass, EmptyState, ErrorState, Field, Loading, PageHeader, Section, SelectField } from '@/components/ui'
import { formatCount, formatDay, formatDayYear, formatDays, formatMoment, formatShare, hoursToDays, plural } from '@/lib/format'
import { useFilters } from '@/lib/params'

const EXPORTS = [
  ['funnel', 'Funnel by drive'],
  ['turnaround', 'Review turnaround by week'],
  ['backlog', 'Backlog by age'],
  ['offers', 'Offers by drive'],
] as const

function ExportMenu({ query }: { query: Query }) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger className={buttonClass('primary', 'max-sm:w-full')}>
        <Download aria-hidden className="size-4" /> Export CSV
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="end" sideOffset={6} className="sheet animate-fade z-50 min-w-60 p-1 shadow-lg">
          {EXPORTS.map(([name, label]) => (
            <DropdownMenu.Item key={name} asChild>
              <a
                href={withQuery(`/api/reports/${name}.csv`, query)}
                download
                className="data-highlighted:bg-accent-wash block rounded px-3 py-2 text-sm outline-none"
              >
                {label}
              </a>
            </DropdownMenu.Item>
          ))}
          <p className="text-ink-soft px-3 pt-1 pb-2 text-xs">Uses the filters on this page.</p>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

function Figure({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="px-4 py-3">
      <dt className="text-sm font-semibold">{label}</dt>
      <dd className="text-2xl font-bold">{value}</dd>
      <dd className="text-ink-soft text-xs">{note}</dd>
    </div>
  )
}

function DriveFunnel({ report }: { report: ReportBundle['funnel'] }) {
  if (report.by_drive.length < 2) return null
  return (
    <details className="border-rule border-t text-sm">
      <summary className="link m-4 w-fit">Break the funnel down by drive</summary>
      {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
      <div className="overflow-x-auto" tabIndex={0} role="region" aria-label="Funnel by drive">
        <table className="data-table min-w-[40rem]">
          <thead>
            <tr>
              <th scope="col">Drive</th>
              {['Submitted', 'Verified', 'Shortlisted', 'Interview', 'Offered'].map((h) => (
                <th key={h} scope="col" className="num">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {report.by_drive.map((row) => (
              <tr key={row.drive}>
                <th scope="row">
                  <Link className="link" to={`/drives/${row.drive}`}>{row.drive}</Link> {row.employer}
                </th>
                {[row.submitted, row.verified, row.shortlisted, row.interview, row.offered].map((n, i) => (
                  <td key={i} className="num">{formatCount(n)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function Body({ data, asOf }: { data: ReportBundle; asOf: string }) {
  const period = `${formatDay(data.start)} to ${formatDayYear(data.end)}`
  const cutoff = formatMoment(data.cutoff)
  const { turnaround, offers, backlog } = data
  return (
    <div className="space-y-10">
      <Section
        id="funnel"
        title="Application funnel"
        note={`Follows applications submitted ${period}. Each step counts those that reached it by ${cutoff}, so recent applications may still move.`}
      >
        <div className="sheet">
          <FunnelChart report={data.funnel} />
          <DriveFunnel report={data.funnel} />
        </div>
      </Section>
      <div className="grid gap-x-8 gap-y-10 xl:grid-cols-2">
        <Section
          id="turnaround"
          title="Verification turnaround"
          note={`Review decisions made ${period}, from queue entry to decision.`}
        >
          <div className="sheet">
            {turnaround.median_hours !== null && (
              <dl className="divide-rule border-rule grid grid-cols-2 divide-x border-b">
                <Figure label="Median" value={`${formatDays(hoursToDays(turnaround.median_hours))} days`} note={`business days, ${plural(turnaround.decisions, 'decision')}`} />
                <Figure label="On time" value={formatShare(turnaround.within_target_share)} note={`${formatCount(turnaround.within_target)} of ${formatCount(turnaround.decisions)} within 2 business days`} />
              </dl>
            )}
            <TurnaroundChart report={turnaround} />
          </div>
        </Section>
        <Section
          id="backlog"
          title="Backlog by age"
          note={`Applications in the queue at ${asOf}. The period does not change this.`}
        >
          <div className="sheet">
            <BacklogChart report={backlog} />
            {backlog.total > 0 && (
              <p className="border-rule text-ink-soft border-t px-4 py-3 text-sm">
                {formatCount(backlog.overdue)} of {formatCount(backlog.total)} are overdue.{' '}
                <Link className="link" to={withQuery('/verification', { view: 'overdue', drive: data.drive })}>Open them</Link>
              </p>
            )}
          </div>
        </Section>
      </div>
      <Section
        id="offers"
        title="Offer outcomes"
        note={`Offers issued ${period}, whenever the application was submitted. This is why the total can differ from the funnel’s Offered step.`}
      >
        <div className="sheet">
          {offers.issued === 0 ? (
            <EmptyState title="No offers issued in this period">Choose a wider date range or another drive.</EmptyState>
          ) : (
            <>
              <dl className="divide-rule border-rule grid grid-cols-3 divide-x border-b">
                <Figure label="Issued" value={formatCount(offers.issued)} note={`to ${plural(offers.students_with_offer, 'student')}`} />
                <Figure label="Standing" value={formatCount(offers.standing)} note={`${formatShare(offers.standing_share)} of issued`} />
                <Figure label="Declined" value={formatCount(offers.withdrawn)} note="withdrawn after the offer" />
              </dl>
              <table className="data-table">
                <caption className="sr-only">Offers by drive</caption>
                <thead>
                  <tr>
                    <th scope="col">Drive</th>
                    <th scope="col" className="num">Issued</th>
                    <th scope="col" className="num">Standing</th>
                    <th scope="col" className="num">Declined</th>
                  </tr>
                </thead>
                <tbody>
                  {offers.by_drive.map((row) => (
                    <tr key={row.drive}>
                      <th scope="row">
                        <Link className="link" to={`/drives/${row.drive}?stage=offered`}>{row.drive}</Link>{' '}
                        <span className="max-sm:block">{row.employer}</span>
                      </th>
                      <td className="num font-semibold!">{formatCount(row.issued)}</td>
                      <td className="num">{formatCount(row.standing)}</td>
                      <td className="num">{formatCount(row.withdrawn)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          )}
        </div>
      </Section>
    </div>
  )
}

export function ReportsPage() {
  const meta = useMeta()
  const { read, set } = useFilters()
  const { hash } = useLocation()
  const { from, to } = usePeriod(meta.data)
  const drive = read('drive')
  const cutoff = read('cutoff')
  const query = { from, to, drive, cutoff }
  const report = useApi<ReportBundle>('/api/reports', query)
  const loaded = !!report.data
  useEffect(() => {
    if (loaded && hash) document.getElementById(hash.slice(1))?.scrollIntoView()
  }, [loaded, hash])

  return (
    <>
      <PageHeader title="Reports" action={<ExportMenu query={query} />}>
        Every figure states what it counts. Exports use the same numbers.
      </PageHeader>
      {meta.data && (
        <div className="mb-8 flex flex-wrap items-end gap-3">
          <PeriodFilter meta={meta.data} />
          <SelectField
            label="Drive"
            className="max-sm:w-[calc(50%-0.375rem)]"
            value={drive}
            options={[['', 'All drives'], ...meta.data.drives.map((d) => [d, d] as const)]}
            onChange={(v) => set({ drive: v })}
          />
          <Field label="Reporting cutoff" className="max-sm:w-[calc(50%-0.375rem)]">
            {(id) => (
              <input
                id={id}
                type="date"
                className="control"
                value={cutoff || meta.data.today}
                max={meta.data.today}
                onChange={(e) => set({ cutoff: e.target.value === meta.data.today ? null : e.target.value })}
              />
            )}
          </Field>
          {(drive || cutoff || read('from') || read('to')) && (
            <Button variant="quiet" onClick={() => set({ drive: null, cutoff: null, from: null, to: null })}>
              Reset
            </Button>
          )}
        </div>
      )}
      {report.error ? (
        <ErrorState error={report.error} retry={() => void report.refetch()} />
      ) : report.data ? (
        <div className={report.isPlaceholderData ? 'opacity-60 transition-opacity' : ''}>
          <Body data={report.data} asOf={meta.data ? formatMoment(meta.data.as_of) : 'now'} />
        </div>
      ) : (
        <div className="sheet"><Loading label="Loading reports" rows={8} /></div>
      )}
    </>
  )
}
