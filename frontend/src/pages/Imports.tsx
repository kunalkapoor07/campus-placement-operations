import { useMutation, useQueryClient } from '@tanstack/react-query'
import { AlertTriangle, Check, Copy, Download, FileCheck2 } from 'lucide-react'
import { type ReactNode, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { get, getText, type ImportPreview, type ImportResult, type SampleFile, write } from '@/api/client'
import { refreshRecords, useApi, useSession } from '@/api/hooks'
import { Alert, Badge, Button, buttonClass, EmptyState, ErrorState, Loading, PageHeader, Section } from '@/components/ui'
import { formatCount, formatMoment, plural } from '@/lib/format'

type Checked = { preview: ImportPreview; file: File | null; key: string }

function form(file: File, fields: Record<string, string> = {}) {
  const data = new FormData()
  data.set('file', file)
  for (const [key, value] of Object.entries(fields)) data.set(key, value)
  return data
}

function RowStatus({ status }: { status: ImportPreview['rows'][number]['status'] }) {
  if (status === 'valid') return <Badge tone="green" icon={Check}>Valid</Badge>
  if (status === 'duplicate') return <Badge tone="amber" icon={Copy}>Duplicate</Badge>
  return <Badge tone="red" icon={AlertTriangle}>Invalid</Badge>
}

function PreviewResult({ preview, footer }: { preview: ImportPreview; footer: ReactNode }) {
  const problems = preview.rows.filter((row) => row.status !== 'valid')
  const [all, setAll] = useState(false)
  const rows = (all ? preview.rows : problems).slice(0, 200)
  return (
    <Section title={`Preview of ${preview.file_name}`} note="Nothing has been saved.">
      <div className="sheet">
        <dl className="divide-rule border-rule grid grid-cols-4 divide-x border-b text-center">
          {(
            [
              ['Total', preview.total],
              ['Valid', preview.valid],
              ['Duplicate', preview.duplicate],
              ['Invalid', preview.invalid],
            ] as const
          ).map(([label, value]) => (
            <div key={label} className="flex flex-col-reverse px-1 py-3">
              <dt className="text-ink-soft text-xs">{label} rows</dt>
              <dd className="text-2xl font-bold">{formatCount(value)}</dd>
            </div>
          ))}
        </dl>
        <div className="p-4">{footer}</div>
        {problems.length === 0 && !all ? (
          <EmptyState title="Every row is ready">
            <Button className="mt-3" onClick={() => setAll(true)}>
              Show all rows
            </Button>
          </EmptyState>
        ) : (
          <>
            <div className="border-rule flex flex-wrap items-center justify-between gap-2 border-t px-4 py-3">
              <h3 className="text-sm font-bold">
                {all ? 'All rows' : `${plural(problems.length, 'row')} that would be skipped`}
              </h3>
              <Button onClick={() => setAll(!all)}>{all ? 'Show only skipped rows' : 'Show all rows'}</Button>
            </div>
            {/* A keyboard user must be able to scroll this region. */}
            {/* eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex */}
            <div className="border-rule max-h-[32rem] overflow-y-auto border-t" tabIndex={0} role="region" aria-label="Row results">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Line</th>
                    <th scope="col" className="max-sm:hidden">Student and drive</th>
                    <th scope="col">Result</th>
                    <th scope="col">What to fix</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row) => (
                    <tr key={row.line}>
                      <th scope="row" className="tabular-nums">{row.line}</th>
                      <td className="tabular-nums max-sm:hidden">
                        <span className="block">{row.student_id || <em className="text-ink-soft">no student ID</em>}</span>
                        <span className="block">{row.drive_id || <em className="text-ink-soft">no drive ID</em>}</span>
                      </td>
                      <td><RowStatus status={row.status} /></td>
                      <td>
                        <span className="text-ink-soft block text-xs sm:hidden">
                          {row.student_id} {row.drive_id}
                        </span>
                        {row.errors.length === 0 ? (
                          <span className="text-ink-soft">Nothing</span>
                        ) : (
                          <ul className="space-y-1">
                            {row.errors.map((error) => (
                              <li key={error.field + error.message}>{error.message}</li>
                            ))}
                          </ul>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </Section>
  )
}

function Outcome({ result }: { result: ImportResult }) {
  const skipped = result.duplicate + result.invalid
  return (
    <Alert
      tone={result.saved ? 'green' : 'amber'}
      live="status"
      title={result.saved ? `Saved ${plural(result.saved, 'application')}` : 'Nothing new to save'}
    >
      <p>
        {plural(result.total, 'row')} read from {result.file_name}.{' '}
        {skipped
          ? `Skipped ${formatCount(skipped)}: ${formatCount(result.duplicate)} duplicate, ${formatCount(result.invalid)} invalid.`
          : 'None were skipped.'}
      </p>
      {result.saved > 0 && (
        <Link className="link" to="/verification?sort=newest">
          See them in the verification queue
        </Link>
      )}
    </Alert>
  )
}

export function ImportsPage() {
  const { user } = useSession()
  const canImport = user?.role === 'coordinator'
  const client = useQueryClient()
  const samples = useApi<SampleFile[]>('/api/imports/samples')
  const history = useApi<ImportResult[]>('/api/imports')
  const input = useRef<HTMLInputElement>(null)
  const [checked, setChecked] = useState<Checked | null>(null)

  const commit = useMutation({
    mutationFn: ({ file, preview, key }: { file: File; preview: ImportPreview; key: string }) =>
      write<ImportResult>('POST', '/api/imports', form(file, { expected_sha256: preview.sha256, idempotency_key: key })),
    onSuccess: async () => {
      setChecked(null)
      if (input.current) input.current.value = ''
      await refreshRecords(client)
    },
  })

  const check = useMutation({
    mutationFn: async (source: { sample: string } | { file: File }): Promise<Checked> => {
      const key = crypto.randomUUID()
      if ('sample' in source && !canImport) {
        // The public path only reads: the server checks its own copy of the sample.
        const preview = await get<ImportPreview>(`/api/imports/samples/${source.sample}/preview`)
        return { preview, file: null, key }
      }
      const file =
        'file' in source
          ? source.file
          : new File([await getText(`/api/imports/samples/${source.sample}`)], source.sample, { type: 'text/csv' })
      return { preview: await write<ImportPreview>('POST', '/api/imports/preview', form(file)), file, key }
    },
    onMutate: () => {
      setChecked(null)
      commit.reset()
    },
    onSuccess: setChecked,
  })

  const busy = check.isPending || commit.isPending
  return (
    <>
      <PageHeader
        title="Import applications"
        action={
          <Button variant="primary" className="max-sm:w-full" disabled={busy} onClick={() => check.mutate({ sample: 'messy_applications.csv' })}>
            <FileCheck2 aria-hidden className="size-4" /> Preview the messy sample
          </Button>
        }
      >
        Every file is checked row by row first. Nothing is saved until a coordinator confirms.
      </PageHeader>

      <div className="grid gap-x-8 gap-y-8 xl:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="min-w-0 space-y-6">
          {canImport ? (
            <div className="sheet p-4">
              <label htmlFor="csv" className="mb-1 block text-sm font-semibold">
                Choose a CSV file
              </label>
              <input
                ref={input}
                id="csv"
                type="file"
                accept=".csv,text/csv"
                disabled={busy}
                aria-describedby="csv-help"
                className="file:border-rule-strong file:bg-sheet file:text-ink w-full text-sm file:mr-3 file:min-h-10 file:rounded-md file:border file:px-4 file:font-semibold"
                onChange={(event) => {
                  const file = event.target.files?.[0]
                  if (file) check.mutate({ file })
                }}
              />
              <p id="csv-help" className="text-ink-soft mt-2 text-sm">
                Up to 2,000 rows and 512 KB. The file is checked and discarded, never stored. Use
                synthetic data only.
              </p>
            </div>
          ) : (
            <Alert tone="blue" live={undefined} title="You can try a dry run">
              Preview any sample file below. Saving rows and checking your own files needs the
              coordinator role{user ? ', which your account does not have.' : '.'}
            </Alert>
          )}

          <div aria-live="polite">{check.isPending && <div className="sheet"><Loading label="Checking every row" /></div>}</div>
          {check.error && <ErrorState error={check.error} />}
          {commit.data && <Outcome result={commit.data} />}

          {checked && (
            <PreviewResult
              key={checked.key}
              preview={checked.preview}
              footer={
                checked.file ? (
                  <div className="space-y-3">
                    {commit.error && <Alert title={commit.error.message}>Nothing was saved twice. It is safe to try again.</Alert>}
                    <div className="flex flex-wrap items-center gap-3">
                      <Button
                        variant="primary"
                        disabled={busy || checked.preview.valid === 0}
                        onClick={() => checked.file && commit.mutate({ file: checked.file, preview: checked.preview, key: checked.key })}
                      >
                        {commit.isPending ? 'Importing…' : `Import valid rows (${formatCount(checked.preview.valid)})`}
                      </Button>
                      <p className="text-ink-soft text-sm">
                        {checked.preview.valid === 0
                          ? 'There are no new valid rows to save.'
                          : `${plural(checked.preview.duplicate + checked.preview.invalid, 'row')} will be skipped.`}
                      </p>
                    </div>
                  </div>
                ) : (
                  <Alert tone="blue" live="status" title="Dry run complete. No records were saved.">
                    A coordinator would now import the {plural(checked.preview.valid, 'valid row')} and
                    send the rest back to be fixed.
                  </Alert>
                )
              }
            />
          )}

          <Section title="Import history" note="Saved, duplicate and invalid rows always add up to the total.">
            <div className="sheet">
              {history.error ? (
                <div className="p-4"><ErrorState error={history.error} retry={() => void history.refetch()} /></div>
              ) : !history.data ? (
                <Loading label="Loading import history" rows={2} />
              ) : history.data.length === 0 ? (
                <EmptyState title="No imports yet">
                  The demo dataset was generated directly, so no file has been imported.
                </EmptyState>
              ) : (
                <table className="data-table">
                  <caption className="sr-only">Completed imports</caption>
                  <thead>
                    <tr>
                      <th scope="col">File</th>
                      <th scope="col" className="num max-sm:hidden">Total</th>
                      <th scope="col" className="num">Saved</th>
                      <th scope="col" className="num">Duplicate</th>
                      <th scope="col" className="num">Invalid</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.data.map((item) => (
                      <tr key={item.id}>
                        <th scope="row">
                          <span className="block font-semibold break-all">{item.file_name}</span>
                          <span className="text-ink-soft block text-xs">
                            {formatMoment(item.created_at)}, {item.created_by}
                          </span>
                        </th>
                        <td className="num max-sm:hidden">{formatCount(item.total)}</td>
                        <td className="num font-semibold!">{formatCount(item.saved)}</td>
                        <td className="num">{formatCount(item.duplicate)}</td>
                        <td className="num">{formatCount(item.invalid)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </Section>
        </div>

        <Section title="Sample files" note="Synthetic rows that match the demo data.">
          {samples.data ? (
            <ul className="sheet divide-rule divide-y">
              {samples.data.map((sample) => (
                <li key={sample.name} className="p-4">
                  <p className="text-sm font-semibold">{sample.title}</p>
                  <p className="text-ink-soft mb-2 text-sm">{sample.description}</p>
                  <div className="flex flex-wrap gap-2">
                    {sample.name !== 'template.csv' && (
                      <Button className="px-3!" disabled={busy} aria-label={`Preview ${sample.title.toLowerCase()}`} onClick={() => check.mutate({ sample: sample.name })}>
                        Preview
                      </Button>
                    )}
                    <a href={`/api/imports/samples/${sample.name}`} download className={buttonClass('quiet', 'px-3!')} aria-label={`Download ${sample.title.toLowerCase()}`}>
                      <Download aria-hidden className="size-4" /> Download
                    </a>
                  </div>
                </li>
              ))}
            </ul>
          ) : samples.error ? (
            <ErrorState error={samples.error} retry={() => void samples.refetch()} />
          ) : (
            <div className="sheet"><Loading label="Loading sample files" /></div>
          )}
        </Section>
      </div>
    </>
  )
}
