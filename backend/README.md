# EAGLE VISION AI Backend

Simulated banking and AI-powered fraud investigation APIs. This backend does
not connect to real banking services or move real money.

## Architecture

- `app/`: FastAPI API, configuration, SQLAlchemy persistence, auth, and services.
- `ai_engine/`: Existing ML, LSTM, graph, hybrid-decision, and RAG modules.
- `alembic/`: Database migrations.
- `saved_models/`: Existing trained artifacts; do not overwrite or retrain them.
- `storage/`: Local SQLite database, document index, and generated reports.

## Setup

Run PowerShell commands from `backend`:

```powershell
Copy-Item .env.example .env
```

Set `JWT_SECRET_KEY` in `.env` to a private random value at least 32 characters
long. Never commit `.env` or use the example placeholder in a deployed system.

Install dependencies into the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The application reads the PaySim CSV at `PAYSIM_DATA_PATH` for transfer
scenarios from the first 100,000 dataset rows. Scenario amounts are restricted
to `TRANSFER` records and the authenticated account's available balance and
remaining daily limit. The source fraud label is informational only; submitted
transfers are assessed again by the live AI pipeline and persisted through the
normal transaction flow. Customer registration does not depend on PaySim.

## Database

The default database is `storage/eagle_vision.db`. For local development,
`AUTO_CREATE_SCHEMA=true` creates missing tables on startup. For a deployed
environment, disable automatic creation and apply migrations:

```powershell
$env:AUTO_CREATE_SCHEMA = "false"
.\.venv\Scripts\alembic.exe upgrade head
```

## Run the API

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

- Health check: `GET /health`
- OpenAPI UI: `http://127.0.0.1:8000/docs`
- Versioned API base: `/api/v1`

## Authentication

`POST /api/v1/auth/register` creates a customer and an active virtual account
with a zero balance (`balance_is_synthetic=false`). The app does not represent
the virtual balance as funds held by a real financial institution.
`POST /api/v1/auth/login` returns a bearer token. Roles are `CUSTOMER`,
`INVESTIGATOR`, and `ADMIN`; staff accounts must be provisioned from
environment-supplied credentials and are never created with hardcoded
passwords.

The bootstrap master administrator username is `admin#1`. To provision it on a
fresh database, set `MASTER_ADMIN_PASSWORD` in the private environment and run:

```powershell
.\.venv\Scripts\python.exe -m app.services.master_admin_bootstrap
```

The password is stored as an Argon2 hash in SQLite, not in a plaintext
credential file. Do not commit the environment value or share it in frontend
code. Passwords must contain a letter, a number, and a special character;
customer and admin-creation requests also require 12-128 characters.

## Demo accounts

The optional seeder creates U001-U007 with the configured behaviour profiles
and PaySim-sampled synthetic balances. These accounts are synthetic test data,
are marked `balance_is_synthetic=true`, and are never created by registration.
They must not be interpreted as deposits or mixed with customer-funded
balances. Set `DEMO_ACCOUNT_PASSWORDS_JSON` in the
private `.env` or process environment to a JSON object with exactly those seven
keys and unique passwords (12-128 characters), then run from `backend`:

```powershell
.\.venv\Scripts\python.exe -m app.services.demo_account_seeder
```

The seeder is repeatable and does not reset existing passwords or balances.
Never commit the configured passwords. Demo identities are customers, not
investigator/admin accounts.

## Virtual deposits and transaction sources

`POST /api/v1/banking/deposits` records a positive INR amount as a simulated
demo deposit. It requires a customer bearer token, an active owned non-demo
account, and an idempotency key. Deposit transactions are stored with the
`SIMULATED_DEMO` source. The account balance, balanced ledger rows, transaction
history, audit entry, notification, and persisted event are written atomically.
No external payment provider is connected. Deposit history is available from
`GET /api/v1/banking/deposits`.

Customer-initiated transfers from regular accounts use the `PRODUCTION` source;
transfers initiated by existing demo-profile accounts use `SIMULATED_DEMO`.
These identify application workflows, not real bank settlement. Investigator
transaction queries default to `PRODUCTION`. Use `source=DEMO` to inspect both
`SIMULATION` and `SIMULATED_DEMO` records, `source=SIMULATED_DEMO` for the
current demo workflow, `source=SIMULATION` for legacy simulation runs, or
`source=ALL` for all persisted records. Demo records remain excluded from
production totals.

## Admin synthetic-data generator

The Eagle Vision dashboard exposes the generator only to `ADMIN` users. Its
backend endpoints are under `/api/v1/admin/simulation`:

- `POST /customers` idempotently ensures a cohort of 24 synthetic customer
  accounts with unique account numbers and UPI IDs.
- `POST /bootstrap-history` creates 15 audited historical transfers per
  customer through the existing ledger transfer service. These historical
  records intentionally do not run live inference.
- `POST /start` starts a bounded live run (1-500 transfers) with a 0-5000 ms
  interval and `NORMAL`, `MIXED`, `FAN_IN`, `FAN_OUT`, `LAYERING`, `CIRCULAR`,
  `RAPID_SUCCESSION`, or `AMOUNT_DEVIATION` scenarios. At most 1,000 live
  generator transactions may be persisted in a rolling 24-hour window.
- `POST /pause`, `/resume`, and `/stop` control the current process's run;
  `GET /status` returns database-derived statistics and recent records.

Generated accounts use the `SIMULATION_CUSTOMER` profile and generated
transactions use a synthetic source label. The scenario is stored separately
from the nullable `synthetic_ground_truth` label: a scenario such as fan-in is
not itself a confirmed fraud label. Live transfers use the regular atomic
transfer, idempotency, ledger, audit, and fraud-assessment flow. Missing model
signals remain unavailable. Database records survive application restarts;
the live task's in-memory pause/resume state does not.

Generation does not train models. The existing offline ML/DL training and
evaluation scripts remain separate, and only explicitly ground-truth-labeled
records could be considered for future training preparation. This generator
assigns no ground-truth labels and does not deploy or replace model artifacts.

The authenticated staff endpoint `POST /api/v1/admin/demo/scenarios` runs the
normal-activity, fan-in, layering, or unusual-amount scenario through the
existing transfer service. Each run requires a unique UUID and returns each
persisted transfer's actual status and available AI outputs. Scenario accounts
must already exist; the endpoint does not seed users, reset passwords, or
modify account balances outside the normal transfer flow. The amount-deviation
signal uses the account's prior outgoing transfer attempts and requires at
least three; insufficient history is reported as unavailable.

Staff accounts are separately provisioned from `STAFF_ACCOUNTS_JSON`, a private
JSON object with `ADMIN` and `INVESTIGATOR` entries (each has `username`,
`email`, and a unique 12-128 character `password`). Provision them with:

```powershell
.\.venv\Scripts\python.exe -m app.services.staff_seeder
```

The staff seeder does not create default credentials or overwrite existing
passwords.

## Transactions

- `POST /api/v1/transactions` submits a transfer through saved XGBoost, LSTM,
  graph, and hybrid assessment components. Every request must provide an
  `idempotency_key`; retries with the same key return the original transfer.
- `GET /api/v1/transactions/me` lists both incoming and outgoing transactions.
- `POST /api/v1/transactions/{transaction_id}/decision` is restricted to
  investigators and admins. Pending and high-risk blocked transfers can be
  approved or rejected once, with the decision and reason recorded.
- Staff-only transaction details include stored model results and an optional
  SHAP explanation from `GET /api/v1/transactions/{transaction_id}/explanation`.

Low-risk transfers move balances automatically after either the complete
ensemble or the documented cold-start fallback approves them. The fallback is
available only when valid XGBoost and sender/receiver graph scores are both
below their existing review thresholds, and no available signal indicates
medium/high risk. Missing LSTM or amount-deviation values remain unknown; they
are never replaced with zero. If XGBoost or graph evidence is unavailable, the
decision remains insufficient and requires review.

The saved decision records the normal/fallback path, decision status, missing
signals, available model outputs, reasons, and 24-hour velocity context. Graph
analysis includes recent transfer attempts, including pending, blocked, and
rejected attempts; the existing graph heuristics and calibrated thresholds
remain authoritative. Medium-risk or insufficient-evidence transfers stay
`UNDER_REVIEW` with funds reserved. High-risk transfers are `BLOCKED` without
debit, credit, or reservation. Staff approval atomically posts a pending
transfer or releases a high-risk block after revalidating account status,
available balance, and daily limits. Rejection never moves money.

## Investigator and admin APIs

- `GET /api/v1/investigations` lists open cases for investigators/admins.
- `POST /api/v1/investigations/{id}/assignment` assigns an open case.
- `POST /api/v1/investigations/{id}/notes` appends an investigator note.
- `GET /api/v1/investigations/{id}/timeline` reads case and transaction audit events.
- `GET /api/v1/notifications/me` lists the authenticated user's notifications;
  `POST /api/v1/notifications/{id}/read` marks only that user's notification read.
- `GET /api/v1/admin/dashboard` returns database-backed counts for admins and
  investigators.
- `GET /api/v1/admin/model-health` reports model artifact availability;
  `/api/v1/admin/rag/health` and `POST /api/v1/admin/rag/query` expose the
  authorized staff RAG support workflow.
- `/api/v1/admin/reports/summary` and `/api/v1/admin/reports/export` provide
  database-backed reports.
- `/api/v1/events/recent` and `/api/v1/events/stream` expose authorized,
  persisted live events, including `SIMULATED_DEMO` transfer events for staff.
  Customers see their own demo deposit events; legacy `SIMULATION` transaction
  events remain excluded.

## Testing

```powershell
.\.venv\Scripts\python.exe -m tests.test_backend_api
.\.venv\Scripts\python.exe -m tests.test_decision_schemas
.\.venv\Scripts\python.exe -m tests.test_behavioral_risk_service
.\.venv\Scripts\python.exe -m tests.test_hybrid_engine
.\.venv\Scripts\python.exe -m tests.test_ml_dl_integration
```

## Progress

See `DEVELOPMENT_PROGRESS.md` for phase status, executed tests, and limitations.
