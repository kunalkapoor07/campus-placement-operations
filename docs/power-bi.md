# Power BI guide

You can rebuild the reports in Power BI Desktop from the four CSV exports. No Power BI file is
included, and this guide has not been run in Power BI.

## 1. Get the data

On the Reports page, choose a period and use **Export CSV**. The same files are at
`/api/reports/{funnel|turnaround|backlog|offers}.csv`, with optional `from`, `to`, `cutoff` and
`drive` parameters (dates as `YYYY-MM-DD`).

In Power BI choose **Get data > Text/CSV** for each file. Name the tables `Funnel`, `Turnaround`,
`Backlog` and `Offers`.

## 2. Export schema

Every file ends with `data_label`, which is always `synthetic`. Keep it visible in the report.

| Table | One row per | Columns |
| --- | --- | --- |
| `Funnel` | drive and stage | `period_start`, `period_end`, `reporting_cutoff`, `drive_id`, `employer`, `stage_order`, `stage`, `applications` |
| `Turnaround` | whole period, plus each week | `period_start`, `period_end`, `reporting_cutoff`, `drive_id`, `scope` (`period` or `week`), `week_start`, `decisions`, `median_business_hours` |
| `Backlog` | age group | `snapshot_at`, `drive_id`, `age_bucket`, `overdue` (`yes` or `no`), `applications` |
| `Offers` | drive | `period_start`, `period_end`, `reporting_cutoff`, `drive_id`, `employer`, `offers_issued`, `offers_standing`, `offers_withdrawn` |

Set `*_start` and `*_end` to Date, `reporting_cutoff` and `snapshot_at` to Date/Time/Timezone, counts
to Whole number and the median to Decimal number. Sort `stage` by `stage_order`.

For a drive filter across `Funnel` and `Offers`, make a table of distinct `drive_id` and `employer`
values and relate it to both.

## 3. Measures

```dax
Applications = SUM ( Funnel[applications] )

Submitted = CALCULATE ( [Applications], ALL ( Funnel[stage], Funnel[stage_order] ), Funnel[stage] = "submitted" )

Share of submitted = DIVIDE ( [Applications], [Submitted] )

Median business days =
    CALCULATE ( MAX ( Turnaround[median_business_hours] ), Turnaround[scope] = "period" ) / 24

Pending = SUM ( Backlog[applications] )

Overdue = CALCULATE ( [Pending], Backlog[overdue] = "yes" )

Offers issued = SUM ( Offers[offers_issued] )

Standing share = DIVIDE ( SUM ( Offers[offers_standing] ), [Offers issued] )
```

`DIVIDE` returns blank when there is no data, the same as the dashboard. Do not sum or average
`median_business_hours`. Medians cannot be combined.

## 4. Suggested visuals

| Question | Visual | Fields |
| --- | --- | --- |
| Where do applications stop? | Bar chart, stages in order | `stage`, `Applications`, `Share of submitted` as tooltip |
| Are reviews getting faster? | Line, with a constant line at 48 | `week_start`, `median_business_hours`, filtered to `scope = week` |
| How old is the queue? | Bar chart | `age_bucket`, `Pending`, coloured by `overdue` |
| Which drives led to offers? | Table | `employer`, `drive_id`, the three offer columns |

## 5. Check it

For the default export (3 August to 18 November 2026) of an unchanged demo database you should see
1,947 submitted, 82 pending, 25 overdue and 149 offers issued. [metrics.md](metrics.md) explains each
definition.
