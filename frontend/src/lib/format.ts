const ZONE = 'Asia/Kolkata'
const day = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', timeZone: ZONE })
const dayYear = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  year: 'numeric',
  timeZone: ZONE,
})
const clock = new Intl.DateTimeFormat('en-GB', {
  hour: '2-digit',
  minute: '2-digit',
  timeZone: ZONE,
})
const integer = new Intl.NumberFormat('en-IN')
const oneDecimal = new Intl.NumberFormat('en-IN', {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

/** A plain date (YYYY-MM-DD) means a calendar day in India. */
function parse(value: string) {
  return new Date(value.length === 10 ? `${value}T00:00:00+05:30` : value)
}

export const formatDay = (value: string) => day.format(parse(value))
export const formatDayYear = (value: string) => dayYear.format(parse(value))
export const formatMoment = (value: string) =>
  `${day.format(parse(value))}, ${clock.format(parse(value))}`
export const formatCount = (value: number) => integer.format(value)
export const formatDays = (value: number) => oneDecimal.format(value)
export const hoursToDays = (hours: number) => hours / 24

export function formatShare(value: number | null | undefined) {
  if (value === null || value === undefined) return 'n/a'
  const percent = value * 100
  return `${percent > 0 && percent < 10 ? oneDecimal.format(percent) : Math.round(percent)}%`
}

export function plural(count: number, one: string, many = `${one}s`) {
  return `${formatCount(count)} ${count === 1 ? one : many}`
}

export const STAGE_LABEL = {
  submitted: 'Submitted',
  verified: 'Verified',
  shortlisted: 'Shortlisted',
  interview: 'Interview',
  offered: 'Offered',
  rejected: 'Rejected',
  withdrawn: 'Withdrawn',
} as const
