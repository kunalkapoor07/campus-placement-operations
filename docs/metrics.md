# Metric definitions

All figures come from `backend/app/reports.py`. The dashboard, the JSON API and the CSV exports call
the same functions, so they always agree. All dates are days in India time (IST).

## Shared terms

| Term | Definition |
| --- | --- |
| Period | From the start of the first day to the end of the last day. |
| Reporting cutoff | End of the chosen day, or now if that is earlier. Events after it are ignored. |
| Business hours | Hours from Monday to Friday, 24 hours a day. Weekends count as zero. Public holidays are **not** excluded. |
| Business day | 24 business hours. |

## Overview counts

| Metric | Definition | Uses the period? |
| --- | --- | --- |
| Pending verification | Applications whose review state is `pending`. | No, it is a snapshot |
| Overdue reviews | Pending applications that entered the queue more than 48 business hours ago. Exactly 48 is on time. | No, it is a snapshot |
| Upcoming drives | Drives whose date has not passed. | No, it is a snapshot |
| Offers issued | Moves into Offered during the period. | Yes |

## Application funnel

- **Who is counted:** applications *submitted* in the period.
- **Each step:** how many of those ever reached the stage by the cutoff. An application rejected after
  an interview still counts at Interview.
- **Of submitted:** step ÷ applications submitted. **Of previous:** step ÷ the step before.
- Recent applications may still move, so the later steps of a recent period look low.

## Verification turnaround

- **Unit:** one review decision (verify, or return for correction) *made* in the period.
- **Clock:** business hours from queue entry to the decision. A resubmitted application starts a new
  clock and is measured separately, so there can be more decisions than applications.
- **Median** is used because a few long waits would distort an average.
- **On time:** decisions within 48 business hours ÷ all decisions.
- Weekly medians cannot be averaged to give the period median. Use the period row.

## Backlog by age

A snapshot of the pending queue, in four groups: under 1, 1 to 2, over 2 up to 4, and over 4 business
days. An upper limit belongs to its own group, so the last two groups add up to the overdue count.
The period does not change it.

## Offer outcomes

- **Issued:** offers made in the period, whenever the application was submitted. This is why it can
  differ from the funnel's Offered step, which follows applications submitted in the period.
- **Declined:** issued offers that were withdrawn by the cutoff. The CSV column is `offers_withdrawn`.
- **Standing:** issued − declined. It does not mean accepted, because acceptance is not recorded.

## When there is no data

A share or median with nothing to divide by is empty, never zero.
