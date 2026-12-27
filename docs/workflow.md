# Application workflow

The server enforces this table for every change. It lives in `backend/app/workflow.py`, and a test
fails if this page and the code disagree.

```mermaid
stateDiagram-v2
    [*] --> Submitted
    Submitted --> Verified: verify
    Submitted --> NeedsCorrection: return_for_correction
    NeedsCorrection --> Submitted: resubmit (new review clock)
    Verified --> Shortlisted: shortlist
    Shortlisted --> Interview: interview
    Interview --> Offered: offer
    Verified --> Rejected: reject
    Shortlisted --> Rejected: reject
    Interview --> Rejected: reject
    Submitted --> Withdrawn: withdraw
    NeedsCorrection --> Withdrawn: withdraw
    Verified --> Withdrawn: withdraw
    Shortlisted --> Withdrawn: withdraw
    Interview --> Withdrawn: withdraw
    Offered --> Withdrawn: withdraw (offer declined)
    Rejected --> [*]
    Withdrawn --> [*]
```

| Action | From | To | Role | Reason needed |
| --- | --- | --- | --- | --- |
| `verify` | Submitted | Verified | Reviewer | No |
| `return_for_correction` | Submitted | Needs correction | Reviewer | Yes |
| `resubmit` | Needs correction | Submitted | Coordinator, Reviewer | Yes |
| `shortlist` | Verified | Shortlisted | Coordinator | No |
| `interview` | Shortlisted | Interview | Coordinator | No |
| `offer` | Interview | Offered | Coordinator | No |
| `reject` | Verified, Shortlisted, Interview | Rejected | Coordinator | Yes |
| `withdraw` | Submitted, Needs correction, Verified, Shortlisted, Interview, Offered | Withdrawn | Coordinator | Yes |

## Rules worth knowing

- **Needs correction is a review state, not a stage.** The application stays at Submitted, leaves
  the active queue, and its review clock stops. `resubmit` puts it back with a new clock.
- **A submitted application cannot be rejected.** Someone must review it first. It can be withdrawn.
- **Roles are separate on purpose.** A reviewer decides verification; a coordinator moves stages and
  imports files. Neither can do both, so one person cannot verify and advance the same record.

## What happens on a change

1. The endpoint checks the session, its CSRF token, and that the role may take this action.
2. The row is locked with `SELECT … FOR UPDATE`.
3. The version sent by the browser is compared with the stored one. A mismatch returns
   `409 stale_version` with the current status, so nobody overwrites a colleague's decision.
4. The state is checked against the table. A wrong move returns `409 invalid_transition` and lists
   what is possible now.
5. The application and its history entry are written in one transaction.

A partial unique index also stops any stage from being entered twice, and check constraints reject a
stage and review state that do not belong together.
