# Synthetic dataset

**All of it is made up.** The code in `backend/app/seed.py` generates one fictional semester
(3 August to 18 December 2026) from the fixed seed `20260803`, so every run gives the same records.
The demo's "now" is Wednesday 18 November 2026, 11:00 IST.

| Records | Count |
| --- | ---: |
| Students | 520 |
| Employers | 20 |
| Drives | 31 |
| Applications | 1,947 |
| History events | 6,741 |

It has no phone numbers, email addresses, résumés, student names, demographics or institute records.
Students are codes such as `SYN26-0042`. Employer names are invented. The rates were chosen to
exercise the screens and do not describe any real placement season.

## Cases built in on purpose

| Case | Where to find it |
| --- | --- |
| Drive with no applications | `DRV-031` |
| Busy upcoming drive | `DRV-026`, 128 applications |
| Overdue review | `APP-01478`, and 24 more in the queue |
| Resolved review | Any verified application, with its history |
| Two periods of different volume | August has 232 submissions, September has 640 |
| Clean import | `clean_applications.csv`, 40 valid rows |
| Overlapping import | `overlap_applications.csv`, 40 rows, half of them already in the clean file |
| Messy import | `messy_applications.csv`, 26 rows: 12 valid, 2 duplicate, 12 invalid |

## Seeding again

`python -m app.cli seed` only adds records that are missing. It never overwrites a change someone
made, and a second run reports that nothing changed. Every export has a `data_label` column that says
`synthetic`.
