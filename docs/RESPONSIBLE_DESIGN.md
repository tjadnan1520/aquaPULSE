# Responsible design

## What the platform does not do

- No automatic dispatch (`auto_dispatch` is always false), valve control, billing or service change.
- No theft or illegal-use finding.
- No "confirmed leak". Wording is "unusual pattern", "needs verification", "suspected".
- No generated readings. Explanations and the Bangla alert are templates filled from stored values.

## What people decide

| Decision | Who |
|---|---|
| Whether to send a crew | Control room coordinator |
| Whether to excavate | Field lead, after verification |
| Whether a signal was a false positive | NRW analyst, recorded as the case outcome when resolving (kept in the audit) |
| Closing or escalating a case | Case owner |

## Honesty about uncertainty

Risk and confidence are separate. Stale or offline feeds cap confidence at 50%, show a banner with the last live time and set "review required". Conflicting signals and alternative explanations are shown beside each item.

## Known false positives

| Situation | Behaviour | Remaining risk |
|---|---|---|
| Billing batch | Marked artifact, meter audit suggested | An unflagged batch smaller than 10% could be missed |
| Demand surge | Labelled demand surge, not a leak | A leak smaller than the surge may be hidden |
| Report flood | De-duplicated, verification first | Coordinated differently worded posts still raise the report score |
| Unrelated complaint | `other` class excluded | The classifier misses about half of these (see model card) |
| Valve or boundary change | Listed as an alternative | Cannot be detected from this data |

## Privacy and security

- Synthetic identities only. Phone numbers and email addresses are redacted in logs.
- Input is validated, uploads limited to 1 MB, UI text escaped, SQL parameterised, no secrets in code. The container runs as a non-root user.

## Not production ready

There is **no authentication or role-based access**. Actor names are typed by the user, so the audit trail is not proof of identity. The reset and failure-simulation endpoints exist for the demo and must be removed or protected. "Reset demo" deletes cases and audit history.
