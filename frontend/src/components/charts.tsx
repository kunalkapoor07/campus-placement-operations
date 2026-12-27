import { useEffect, useRef, useState } from 'react'
import type { FunnelReport, ReportBundle, TurnaroundReport } from '@/api/client'
import {
  formatCount,
  formatDay,
  formatDays,
  formatShare,
  hoursToDays,
  STAGE_LABEL,
} from '@/lib/format'
import { EmptyState } from './ui'

function Bar({ share, tone = 'bg-accent' }: { share: number; tone?: string }) {
  return (
    <div aria-hidden className="h-4 w-full">
      <div
        className={`h-full rounded-r-[4px] ${tone}`}
        style={{ width: share > 0 ? `max(3px, ${share * 100}%)` : 0 }}
      />
    </div>
  )
}

/** The bars sit inside a real table, so the chart is its own tabular view. */
export function FunnelChart({ report }: { report: FunnelReport }) {
  const submitted = report.steps[0]?.count ?? 0
  if (submitted === 0) {
    return (
      <EmptyState title="No applications in this period">
        Percentages need at least one submitted application. Choose a wider date range.
      </EmptyState>
    )
  }
  return (
    <table className="data-table">
      <caption className="sr-only">
        Of {submitted} applications submitted in the period, how many reached each stage
      </caption>
      <thead>
        <tr>
          <th scope="col">Stage reached</th>
          <th scope="col" className="w-full max-sm:hidden">
            <span className="sr-only">Bar</span>
          </th>
          <th scope="col" className="num">Applications</th>
          <th scope="col" className="num">Of submitted</th>
          <th scope="col" className="num max-md:hidden">Of previous</th>
        </tr>
      </thead>
      <tbody>
        {report.steps.map((step) => (
          <tr key={step.stage}>
            <th scope="row">
              {STAGE_LABEL[step.stage]}
              <div className="mt-1.5 sm:hidden">
                <Bar share={step.share_of_submitted ?? 0} />
              </div>
            </th>
            <td className="max-sm:hidden">
              <Bar share={step.share_of_submitted ?? 0} />
            </td>
            <td className="num font-semibold!">{formatCount(step.count)}</td>
            <td className="num">{formatShare(step.share_of_submitted)}</td>
            <td className="num text-ink-soft max-md:hidden">
              {step.share_of_previous === null ? '–' : formatShare(step.share_of_previous)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

export function BacklogChart({ report }: { report: ReportBundle['backlog'] }) {
  if (report.total === 0) {
    return <EmptyState title="The verification queue is empty">Nothing is waiting for review.</EmptyState>
  }
  const largest = Math.max(...report.buckets.map((b) => b.count))
  return (
    <table className="data-table">
      <caption className="sr-only">Applications waiting for review, by business-day age</caption>
      <thead>
        <tr>
          <th scope="col">Time in queue</th>
          <th scope="col" className="w-2/5 max-sm:hidden">
            <span className="sr-only">Bar</span>
          </th>
          <th scope="col" className="num">Applications</th>
        </tr>
      </thead>
      <tbody>
        {report.buckets.map((bucket) => (
          <tr key={bucket.key}>
            <th scope="row">
              {bucket.label}
              {bucket.overdue && <span className="text-red-ink font-semibold"> (overdue)</span>}
            </th>
            <td className="max-sm:hidden">
              <Bar
                share={bucket.count / largest}
                tone={bucket.overdue ? 'bg-red-mark' : 'bg-accent'}
              />
            </td>
            <td className="num font-semibold!">{formatCount(bucket.count)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

function useWidth() {
  const ref = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    const node = ref.current
    if (!node) return
    const observer = new ResizeObserver(([entry]) => {
      if (entry) setWidth(Math.round(entry.contentRect.width))
    })
    observer.observe(node)
    return () => observer.disconnect()
  }, [])
  return [ref, width] as const
}

const HEIGHT = 230
const PAD = { top: 26, right: 40, bottom: 28, left: 30 }

export function TurnaroundChart({ report }: { report: TurnaroundReport }) {
  const [ref, width] = useWidth()
  const [active, setActive] = useState<number | null>(null)
  const points = report.weeks.map((week) => ({ ...week, days: hoursToDays(week.median_hours) }))
  if (points.length === 0) {
    return (
      <EmptyState title="No review decisions in this period">
        A median needs at least one completed review. Choose a wider date range.
      </EmptyState>
    )
  }

  const target = hoursToDays(report.target_hours)
  const top = Math.ceil(Math.max(target, ...points.map((p) => p.days)) + 0.3)
  const innerWidth = Math.max(0, width - PAD.left - PAD.right)
  const innerHeight = HEIGHT - PAD.top - PAD.bottom
  const x = (i: number) =>
    PAD.left + (points.length === 1 ? innerWidth / 2 : (i / (points.length - 1)) * innerWidth)
  const y = (days: number) => PAD.top + innerHeight * (1 - days / top)
  const every = Math.max(1, Math.ceil(points.length / Math.max(2, Math.floor(innerWidth / 64))))
  const last = points.length - 1
  const shown = active === null ? null : points[Math.min(active, last)]

  function track(clientX: number, box: DOMRect) {
    const ratio = (clientX - box.left - PAD.left) / (innerWidth || 1)
    setActive(Math.min(last, Math.max(0, Math.round(ratio * last))))
  }

  return (
    <div className="p-4">
      <div ref={ref} className="relative">
        {width > 0 && (
          <svg
            width={width}
            height={HEIGHT}
            role="img"
            aria-label={`Weekly median review turnaround in business days, against a target of ${target}. The values are in the table below.`}
            onPointerMove={(e) => track(e.clientX, e.currentTarget.getBoundingClientRect())}
            onPointerLeave={() => setActive(null)}
          >
            {Array.from({ length: top + 1 }, (_, tick) => (
              <g key={tick}>
                <line
                  x1={PAD.left}
                  x2={width - PAD.right}
                  y1={y(tick)}
                  y2={y(tick)}
                  stroke="var(--color-rule)"
                />
                <text x={PAD.left - 10} y={y(tick) + 4} textAnchor="end" className="fill-ink-soft text-xs tabular-nums">
                  {tick}
                </text>
              </g>
            ))}
            <text x={0} y={12} className="fill-ink-soft text-xs">
              Business days
            </text>
            <line
              x1={PAD.left}
              x2={width - PAD.right}
              y1={y(target)}
              y2={y(target)}
              stroke="var(--color-ink-soft)"
              strokeWidth={1.5}
              strokeDasharray="6 4"
            />
            <text x={width - PAD.right} y={y(target) - 7} textAnchor="end" className="fill-ink-soft text-xs">
              Target: {target} days
            </text>
            {points.map((p, i) =>
              (last - i) % every === 0 ? (
                <text key={p.week_start} x={x(i)} y={HEIGHT - 6} textAnchor="middle" className="fill-ink-soft text-xs">
                  {formatDay(p.week_start)}
                </text>
              ) : null,
            )}
            {shown && active !== null && (
              <line x1={x(active)} x2={x(active)} y1={PAD.top} y2={HEIGHT - PAD.bottom} stroke="var(--color-rule-strong)" />
            )}
            <polyline
              fill="none"
              stroke="var(--color-accent)"
              strokeWidth={2}
              strokeLinejoin="round"
              strokeLinecap="round"
              points={points.map((p, i) => `${x(i)},${y(p.days)}`).join(' ')}
            />
            {points.map((p, i) =>
              i === last || i === active ? (
                <circle key={p.week_start} cx={x(i)} cy={y(p.days)} r={5} fill="var(--color-accent)" stroke="var(--color-sheet)" strokeWidth={2} />
              ) : null,
            )}
            <text x={x(last) + 9} y={y(points[last]?.days ?? 0) + 4} className="fill-ink text-xs font-bold">
              {formatDays(points[last]?.days ?? 0)}
            </text>
          </svg>
        )}
        {shown && active !== null && (
          <div
            className="border-rule bg-sheet pointer-events-none absolute top-0 rounded-md border px-3 py-2 text-xs shadow-md"
            style={x(active) > width / 2 ? { right: width - x(active) + 10 } : { left: x(active) + 10 }}
          >
            <p className="text-sm font-bold">{formatDays(shown.days)} business days</p>
            <p className="text-ink-soft">Week of {formatDay(shown.week_start)}</p>
            <p className="text-ink-soft">{formatCount(shown.decisions)} decisions</p>
          </div>
        )}
      </div>
      <details className="mt-2 text-sm">
        <summary className="link w-fit py-1">View weekly values as a table</summary>
        <table className="data-table mt-2">
          <thead>
            <tr>
              <th scope="col">Week of</th>
              <th scope="col" className="num">Decisions</th>
              <th scope="col" className="num">Median business days</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.week_start}>
                <th scope="row">{formatDay(p.week_start)}</th>
                <td className="num">{formatCount(p.decisions)}</td>
                <td className="num">{formatDays(p.days)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </div>
  )
}
