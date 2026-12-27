import type { Meta } from '@/api/client'
import { useFilters } from '@/lib/params'
import { Field, SelectField } from './ui'

/** Reads the selected period from the URL, falling back to the semester to date. */
export function usePeriod(meta: Meta | undefined) {
  const { read } = useFilters()
  const valid = (value: string) => (/^\d{4}-\d{2}-\d{2}$/.test(value) ? value : '')
  return {
    from: valid(read('from')) || meta?.semester_start || '',
    to: valid(read('to')) || meta?.today || '',
  }
}

export function PeriodFilter({ meta }: { meta: Meta }) {
  const { set } = useFilters()
  const { from, to } = usePeriod(meta)
  const preset = meta.presets.find((p) => p.start === from && p.end === to)?.key ?? 'custom'
  const options = [
    ...meta.presets.map((p) => [p.key, p.label] as const),
    ...(preset === 'custom' ? [['custom', 'Custom dates'] as const] : []),
  ]
  return (
    <>
      <SelectField
        label="Period"
        className="w-52 max-sm:w-full"
        value={preset}
        options={options}
        onChange={(key) => {
          const chosen = meta.presets.find((p) => p.key === key)
          if (chosen) set({ from: chosen.start, to: chosen.end })
        }}
      />
      <Field label="From" className="max-sm:w-[calc(50%-0.375rem)]">
        {(id) => (
          <input
            id={id}
            type="date"
            className="control w-full"
            value={from}
            max={to}
            onChange={(e) => e.target.value && set({ from: e.target.value, to })}
          />
        )}
      </Field>
      <Field label="To" className="max-sm:w-[calc(50%-0.375rem)]">
        {(id) => (
          <input
            id={id}
            type="date"
            className="control w-full"
            value={to}
            min={from}
            onChange={(e) => e.target.value && set({ from, to: e.target.value })}
          />
        )}
      </Field>
    </>
  )
}
