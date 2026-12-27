import { X } from 'lucide-react'
import { Dialog } from 'radix-ui'
import { type FormEvent, useId, useState } from 'react'
import { Link } from 'react-router-dom'
import { type ActionOption, ApiError, type ApplicationDetail } from '@/api/client'
import { useApplication, useApplicationAction, useSession } from '@/api/hooks'
import { formatDayYear, formatDays, formatMoment, hoursToDays } from '@/lib/format'
import { useFilters } from '@/lib/params'
import { Alert, Button, buttonClass, ErrorState, Loading, StatusBadge } from './ui'

const PROMPT: Partial<Record<ActionOption['action'], string>> = {
  return_for_correction: 'What needs correcting?',
  resubmit: 'What was corrected?',
  reject: 'Why is it rejected?',
  withdraw: 'Why is it withdrawn?',
}

function Actions({ record }: { record: ApplicationDetail }) {
  const { user } = useSession()
  const mutation = useApplicationAction(record.id)
  const [chosen, setChosen] = useState<ActionOption | null>(null)
  const [reason, setReason] = useState('')
  const [missing, setMissing] = useState(false)
  const [done, setDone] = useState('')
  const field = useId()

  if (!user) {
    return (
      <Alert tone="blue" live={undefined}>
        This demo is read-only. With a staff account, a reviewer could verify this record or return
        it for correction from here.
      </Alert>
    )
  }

  function run(option: ActionOption, why?: string) {
    setDone('')
    mutation.mutate(
      { action: option.action, expected_version: record.version, reason: why ?? null },
      {
        onSuccess: (next) => {
          setChosen(null)
          setReason('')
          setDone(`Saved. This application is now “${next.status_label}”.`)
        },
      },
    )
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!chosen) return
    if (!reason.trim()) {
      setMissing(true)
      document.getElementById(field)?.focus()
      return
    }
    run(chosen, reason)
  }

  return (
    <div className="space-y-3">
      <div role="status">{done && <Alert tone="green" live={undefined}>{done}</Alert>}</div>
      {mutation.error && (
        <Alert title={mutation.error.message}>
          {mutation.error instanceof ApiError && mutation.error.status === 409 && (
            <LoadLatest id={record.id} onLoaded={mutation.reset} />
          )}
        </Alert>
      )}
      {record.available_actions.length === 0 && (
        <p className="text-ink-soft text-sm">
          Your {user.role} role has no actions for an application that is “{record.status_label}”.
        </p>
      )}
      {chosen ? (
        <form onSubmit={submit} noValidate className="space-y-3">
          <div>
            <label htmlFor={field} className="mb-1 block text-sm font-semibold">
              {PROMPT[chosen.action] ?? 'Reason'}
            </label>
            <textarea
              id={field}
              className="control h-24 w-full py-2"
              maxLength={300}
              value={reason}
              aria-invalid={missing}
              aria-describedby={`${field}-help`}
              // The person just chose this action, so typing is the next step.
              // eslint-disable-next-line jsx-a11y/no-autofocus
              autoFocus
              onChange={(e) => {
                setReason(e.target.value)
                setMissing(false)
              }}
            />
            <p
              id={`${field}-help`}
              className={`mt-1 text-xs ${missing ? 'text-red-ink font-semibold' : 'text-ink-soft'}`}
            >
              {missing ? 'Enter a reason first.' : 'Shown in the history below.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" variant="primary" disabled={mutation.isPending}>
              {chosen.label}
            </Button>
            <Button
              onClick={() => {
                setChosen(null)
                setMissing(false)
                mutation.reset()
              }}
            >
              Cancel
            </Button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          {record.available_actions.map((option, index) => (
            <Button
              key={option.action}
              variant={
                index === 0 && !option.reason_required
                  ? 'primary'
                  : option.action === 'reject' || option.action === 'withdraw'
                    ? 'danger'
                    : 'secondary'
              }
              disabled={mutation.isPending}
              onClick={() => (option.reason_required ? setChosen(option) : run(option))}
            >
              {option.label}
            </Button>
          ))}
        </div>
      )}
    </div>
  )
}

function LoadLatest({ id, onLoaded }: { id: number; onLoaded: () => void }) {
  const { refetch, isFetching } = useApplication(id)
  return (
    <Button
      className="mt-2"
      disabled={isFetching}
      onClick={() => void refetch().then(onLoaded)}
    >
      Load the latest version
    </Button>
  )
}

function Fact({ term, children }: { term: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-ink-soft text-xs">{term}</dt>
      <dd className="font-medium">{children}</dd>
    </div>
  )
}

function Record({ record }: { record: ApplicationDetail }) {
  return (
    <div className="space-y-7">
      <div className="flex flex-wrap items-center gap-3">
        <StatusBadge row={record} />
        {record.age_business_days !== null && record.review_due_at && (
          <span className="text-ink-soft text-sm">
            {record.overdue ? 'Was due' : 'Due'} {formatMoment(record.review_due_at)}
          </span>
        )}
      </div>
      <Actions key={record.id} record={record} />
      <dl className="grid grid-cols-2 gap-x-6 gap-y-3 text-sm">
        <Fact term="Drive">
          <Link className="link" to={`/drives/${record.drive}`}>
            {record.drive}
          </Link>
          <span className="block">{record.employer}</span>
        </Fact>
        <Fact term="Role">{record.role_title}</Fact>
        <Fact term="Programme">
          {record.programme}, {record.graduation_year}
        </Fact>
        <Fact term="Drive date">{formatDayYear(record.drive_date)}</Fact>
        <Fact term="Submitted">{formatMoment(record.submitted_at)}</Fact>
        <Fact term="Time in queue">
          {record.age_business_days === null
            ? 'Not in queue'
            : `${formatDays(record.age_business_days)} business days`}
        </Fact>
        <Fact term="Reviewer">{record.reviewer ?? 'Unassigned'}</Fact>
        <Fact term="Received through">
          <span className="capitalize">{record.channel}</span>
          {record.import_file && <span className="block break-all">{record.import_file}</span>}
        </Fact>
        {record.review_note && (
          <div className="col-span-2">
            <Fact term="Review note">{record.review_note}</Fact>
          </div>
        )}
      </dl>
      <section aria-labelledby="history-heading">
        <h3 id="history-heading" className="mb-3 font-bold">
          History
        </h3>
        <ol className="border-rule ml-1.5 border-l-2">
          {record.history.map((entry) => (
            <li key={entry.id} className="relative pb-4 pl-5 last:pb-0">
              <span
                aria-hidden
                className="bg-accent ring-paper absolute top-1.5 -left-[6px] size-2.5 rounded-full ring-2"
              />
              <p className="text-sm font-semibold">{entry.title}</p>
              <p className="text-ink-soft text-xs">
                {formatMoment(entry.occurred_at)}, {entry.actor}
                {entry.turnaround_hours !== null &&
                  `, decided after ${formatDays(hoursToDays(entry.turnaround_hours))} business days`}
              </p>
              {entry.reason && <p className="mt-1 text-sm">{entry.reason}</p>}
            </li>
          ))}
        </ol>
      </section>
    </div>
  )
}

/** Opens for ?application=ID on any page, so a record can be linked directly. */
export function ApplicationSheet() {
  const { read, set } = useFilters()
  const raw = read('application')
  const id = /^\d{1,9}$/.test(raw) ? Number(raw) : null
  const { data, error, refetch } = useApplication(id)
  return (
    <Dialog.Root
      open={id !== null}
      onOpenChange={(open) => {
        if (!open) set({ application: null }, { keepPage: true })
      }}
    >
      <Dialog.Portal>
        <Dialog.Overlay className="bg-ink/40 animate-fade fixed inset-0 z-40" />
        <Dialog.Content
          aria-describedby={undefined}
          className="bg-paper animate-sheet fixed inset-y-0 right-0 z-50 w-full max-w-lg overflow-y-auto p-5 shadow-xl sm:p-7"
        >
          <div className="mb-4 flex items-start justify-between gap-4">
            <Dialog.Title className="text-xl leading-tight font-bold">
              {data ? data.student : 'Application'}
              {data && (
                <span className="text-ink-soft block text-sm font-normal">{data.reference}</span>
              )}
            </Dialog.Title>
            <Dialog.Close className={buttonClass('quiet', '-mt-1 -mr-3 px-3')} aria-label="Close record">
              <X aria-hidden className="size-5" />
            </Dialog.Close>
          </div>
          {data ? (
            <Record record={data} />
          ) : error ? (
            <ErrorState error={error} retry={() => void refetch()} />
          ) : (
            <Loading label="Loading application" />
          )}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  )
}
