# API integration report

Vice Banks and Eagle Vision AI are independent static HTML route loaders served
by the same FastAPI application. Both use same-origin requests under
`/api/v1/`; the backend serves Vice Banks at `/` and Eagle Vision AI at
`/eagle/`. Authenticated requests use bearer tokens, and API errors are shown
as errors rather than converted into sample successes.

## Vice Banks customer routes

- `POST /auth/register`, `POST /auth/login`, `GET /auth/me`, `PATCH /auth/me`
- `GET /accounts/me`, `GET /accounts/me/summary`, `GET /accounts/me/statement`
- `GET /accounts/recipients/{account_number}`
- `POST /transactions`, `GET /transactions/me`
- `GET /banking/deposits`, `POST /banking/deposits`
- `GET /banking/beneficiaries`, `POST /banking/beneficiaries`, `DELETE /banking/beneficiaries/{id}`
- `GET /banking/cards`, `POST /banking/cards`, card freeze/unfreeze routes
- Transaction PIN, scheduled-transfer, support, and notification routes

New accounts start at a zero balance. Transfers and deposits update persistent
account, transaction, ledger, notification, audit, and event records. Deposits
are virtual funds; no external payment service is connected.

## Eagle Vision AI staff routes

- `GET /transactions`, transaction details and explanations, and
  `POST /transactions/{id}/decision`
- `GET /investigations`, assignment, notes, timeline, resolve, and escalate
- `GET /accounts` and staff-authorized account detail and account-action routes
- `GET /admin/dashboard`, model health, RAG health/query, report summary/export,
  and network data
- `GET /notifications/me`, `POST /notifications/{id}/read`
- `GET /events/recent` and authenticated `GET /events/stream`
- Master-admin-only staff account administration routes

The dashboard counts and transaction lists use production database records.
Simulation-source transactions are excluded from the live staff views and event
feed. RAG is an investigator support feature, not an input to the transaction
decision engine; its health endpoint reports local service availability.

## Security and scope

- API role and ownership checks are enforced by FastAPI.
- Customer transactions do not expose internal model scores or investigation
  notes. Investigator decisions are audited and revalidate account status,
  reservations, balances, and daily transfer limits.
- This is a virtual-banking simulation, not a financial institution or payment
  processor.
