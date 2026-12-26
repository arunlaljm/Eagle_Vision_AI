# Transaction Lifecycle

## Live customer transfer

1. An authenticated customer submits receiver, amount, and an idempotency key.
2. The API resolves and validates the active receiver. The service verifies
   sender eligibility, account status, available balance, limits, and duplicate
   request protection.
3. The transaction attempt is persisted and assessed by the existing AI
   pipeline using eligible history.
4. The transaction and prediction store model outputs, availability, reasons,
   behavioural and graph evidence, and final decision.
5. The service applies the existing decision policy:
   - LOW with no required review: complete the transfer and post a balanced
     debit and credit atomically.
   - MEDIUM: hold funds and set `UNDER_REVIEW`; do not post money movement.
   - HIGH: set `BLOCKED`; do not post money movement.
   - INCOMPLETE: preserve missing evidence and require safe review; do not
     silently treat missing output as low risk.
6. Staff approval completes a held transfer through the service exactly once.
   Rejection records the decision and does not post a transfer.
7. Audit records, notifications, and live events are maintained by the
   existing service.

## Idempotency and ledger

The transaction table enforces sender/idempotency-key uniqueness. A duplicate
key cannot create another transfer. Account updates and ledger postings are
performed in the same database transaction. Completed postings consist of one
debit and one matching credit. Pending, blocked, rejected, and failed attempts
are not completed ledger flows.

The investigator explanation checks posting entries before stating that money
moved. A `COMPLETED` status without balanced postings is reported as a ledger
inconsistency, not as verified movement.

## Historical synthetic bootstrap

The admin historical bootstrap uses a dedicated `DEMO_BOOTSTRAP` source,
idempotent transfer keys, explicit synthetic provenance, audit records, and
the same balance/ledger transfer service. It can assign historical timestamps
to exercise sequential features, but intentionally does not run a live AI
assessment. Such transactions remain `INCOMPLETE` for risk, and no prediction
is fabricated.

## Administrator decisions

The transaction decision endpoint is staff-only. The acting staff identity,
decision timestamp, reason, and resulting status are retained. Only an
authorized approval of an eligible held transaction can create ledger
postings; rejected or blocked transactions do not move money.

## Verification

Check a transaction through:

- `GET /api/v1/transactions/{id}/detail` for transaction, prediction,
  investigation, decision actor, and related history.
- `GET /api/v1/transactions/{id}/explanation` for staff-only simple and
  technical evidence, including ledger verification.
- The account's customer transaction history for its own visible records.

The exact routes and response fields may evolve with the API schemas; consult
the route and schema source before building an external client.
