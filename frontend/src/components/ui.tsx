import {
  AlertTriangle,
  Ban,
  Check,
  CircleDot,
  Clock,
  Inbox,
  Lock,
  Star,
  Undo2,
  Users,
} from 'lucide-react'
import { type ComponentProps, type ReactNode, useEffect, useId, useState } from 'react'
import { ApiError, type ApplicationRow, type DriveRow } from '@/api/client'
import { formatCount } from '@/lib/format'

const BUTTON = {
  primary: 'bg-accent text-white hover:bg-accent-deep border-transparent',
  secondary: 'bg-sheet text-ink border-rule-strong hover:bg-well',
  quiet: 'bg-transparent text-ink border-transparent hover:bg-well',
  danger: 'bg-sheet text-red-ink border-red-mark hover:bg-red-wash',
}
export function buttonClass(variant: keyof typeof BUTTON = 'secondary', extra = '') {
  return `inline-flex min-h-10 items-center justify-center gap-2 rounded-md border px-4 py-2 text-sm font-semibold transition-colors disabled:cursor-not-allowed disabled:opacity-55 ${BUTTON[variant]} ${extra}`
}
export function Button({
  variant = 'secondary',
  className = '',
  ...props
}: ComponentProps<'button'> & { variant?: keyof typeof BUTTON }) {
  return <button type="button" className={buttonClass(variant, className)} {...props} />
}

export function PageHeader({
  title,
  children,
  action,
}: {
  title: string
  children?: ReactNode
  action?: ReactNode
}) {
  useEffect(() => {
    document.title = `${title} · Campus Placement Operations`
  }, [title])
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-4">
      <div className="min-w-0">
        <h1 tabIndex={-1} className="text-[1.75rem] leading-tight font-bold tracking-tight">
          {title}
        </h1>
        {children && <div className="text-ink-soft mt-1 max-w-[65ch]">{children}</div>}
      </div>
      {action && <div className="flex flex-wrap gap-2 max-sm:w-full">{action}</div>}
    </header>
  )
}

export function Section({
  title,
  note,
  aside,
  children,
  id,
}: {
  title: string
  note?: ReactNode
  aside?: ReactNode
  children: ReactNode
  id?: string
}) {
  const heading = useId()
  return (
    <section id={id} aria-labelledby={heading} className="min-w-0 scroll-mt-20">
      <div className="mb-3 flex flex-wrap items-end justify-between gap-x-4 gap-y-1">
        <div>
          <h2 id={heading} className="text-lg leading-snug font-bold">
            {title}
          </h2>
          {note && <p className="text-ink-soft max-w-[70ch] text-sm">{note}</p>}
        </div>
        {aside}
      </div>
      {children}
    </section>
  )
}

const TONE = {
  amber: 'bg-amber-wash text-amber-ink',
  red: 'bg-red-wash text-red-ink',
  plum: 'bg-plum-wash text-plum-ink',
  blue: 'bg-blue-wash text-blue-ink',
  teal: 'bg-accent-wash text-accent-deep',
  green: 'bg-green-wash text-green-ink',
  grey: 'bg-well text-ink-soft',
}
export function Badge({
  tone,
  icon: Icon,
  children,
}: {
  tone: keyof typeof TONE
  icon: typeof Clock
  children: ReactNode
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-xs font-semibold whitespace-nowrap ${TONE[tone]}`}
    >
      <Icon aria-hidden className="size-3.5 shrink-0" />
      {children}
    </span>
  )
}

export function StatusBadge({ row }: { row: ApplicationRow }) {
  if (row.overdue) return <Badge tone="red" icon={AlertTriangle}>Overdue review</Badge>
  if (row.review_state === 'pending') return <Badge tone="amber" icon={Clock}>Pending verification</Badge>
  if (row.review_state === 'needs_correction') return <Badge tone="plum" icon={Undo2}>Needs correction</Badge>
  switch (row.stage) {
    case 'verified':
      return <Badge tone="blue" icon={Check}>Verified</Badge>
    case 'shortlisted':
      return <Badge tone="teal" icon={CircleDot}>Shortlisted</Badge>
    case 'interview':
      return <Badge tone="teal" icon={Users}>Interview</Badge>
    case 'offered':
      return <Badge tone="green" icon={Star}>Offered</Badge>
    case 'rejected':
      return <Badge tone="grey" icon={Ban}>Rejected</Badge>
    default:
      return <Badge tone="grey" icon={Undo2}>Withdrawn</Badge>
  }
}

export function DriveBadge({ status }: { status: DriveRow['status'] }) {
  if (status === 'open') return <Badge tone="green" icon={CircleDot}>Open</Badge>
  if (status === 'closed') return <Badge tone="blue" icon={Lock}>Applications closed</Badge>
  return <Badge tone="grey" icon={Check}>Completed</Badge>
}

export function EmptyState({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-10 text-center">
      <Inbox aria-hidden className="text-rule-strong mx-auto mb-2 size-7" />
      <p className="font-semibold">{title}</p>
      {children && <div className="text-ink-soft mx-auto mt-1 max-w-[50ch] text-sm">{children}</div>}
    </div>
  )
}

export function Alert({
  tone = 'red',
  title,
  children,
  live = 'alert',
}: {
  tone?: 'red' | 'green' | 'blue' | 'amber'
  title?: string
  children?: ReactNode
  live?: 'alert' | 'status' | undefined
}) {
  return (
    <div role={live} className={`rounded-md px-4 py-3 text-sm ${TONE[tone]}`}>
      {title && <p className="font-semibold">{title}</p>}
      {children}
    </div>
  )
}

export function ErrorState({ error, retry }: { error: unknown; retry?: () => void }) {
  const known = error instanceof ApiError
  return (
    <Alert title={known ? error.message : 'This page could not be loaded.'}>
      {retry && (
        <Button className="mt-3" onClick={retry}>
          Try again
        </Button>
      )}
    </Alert>
  )
}

export function Loading({ label = 'Loading', rows = 5 }: { label?: string; rows?: number }) {
  return (
    <div role="status" className="space-y-3 p-4">
      <span className="sr-only">{label}…</span>
      {Array.from({ length: rows }, (_, i) => (
        <div key={i} className="bg-well h-6 animate-pulse rounded" />
      ))}
    </div>
  )
}

export function Field({
  label,
  children,
  className = '',
}: {
  label: string
  children: (id: string) => ReactNode
  className?: string
}) {
  const id = useId()
  return (
    <div className={`flex min-w-0 flex-col gap-1 ${className}`}>
      <label htmlFor={id} className="text-ink-soft text-xs font-semibold">
        {label}
      </label>
      {children(id)}
    </div>
  )
}

export function SelectField<T extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: {
  label: string
  value: T
  options: readonly (readonly [T, string])[]
  onChange: (value: T) => void
  className?: string
}) {
  return (
    <Field label={label} className={className}>
      {(id) => (
        <select
          id={id}
          className="control w-full pr-8"
          value={value}
          onChange={(event) => onChange(event.target.value as T)}
        >
          {options.map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
}

/** Types freely, then applies after a short pause so each keystroke is not a request. */
export function SearchField({
  label,
  placeholder,
  value,
  onChange,
}: {
  label: string
  placeholder: string
  value: string
  onChange: (value: string) => void
}) {
  const [text, setText] = useState(value)
  const [applied, setApplied] = useState(value)
  if (value !== applied) {
    setApplied(value)
    setText(value)
  }
  useEffect(() => {
    if (text === value) return
    const timer = setTimeout(() => {
      setApplied(text)
      onChange(text)
    }, 250)
    return () => clearTimeout(timer)
  }, [text, value, onChange])
  return (
    <Field label={label} className="min-w-56 flex-1 max-sm:basis-full">
      {(id) => (
        <input
          id={id}
          type="search"
          className="control w-full"
          placeholder={placeholder}
          maxLength={60}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      )}
    </Field>
  )
}

export function Pagination({
  page,
  pageSize,
  total,
  noun,
  onPage,
}: {
  page: number
  pageSize: number
  total: number
  noun: string
  onPage: (page: number) => void
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const first = total === 0 ? 0 : Math.min((page - 1) * pageSize + 1, total)
  const last = Math.min(page * pageSize, total)
  return (
    <nav
      aria-label={`${noun} pages`}
      className="border-rule flex flex-wrap items-center justify-between gap-3 border-t px-4 py-3 text-sm"
    >
      <p aria-live="polite" className="text-ink-soft tabular-nums">
        {formatCount(first)} to {formatCount(last)} of {formatCount(total)} {noun}
      </p>
      <div className="flex gap-2">
        <Button disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Previous
        </Button>
        <Button disabled={page >= pages} onClick={() => onPage(page + 1)}>
          Next
        </Button>
      </div>
    </nav>
  )
}
