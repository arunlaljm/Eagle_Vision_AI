# Database and API Flow

## Persistence

The application uses the configured SQLAlchemy database for both Vice Banks
and Eagle Vision. The default configuration points to
`backend/storage/eagle_vision.db`; deployment may provide another configured
URL. There is no separate synthetic transaction database.

Core records include users, accounts, transactions, ledger entries,
predictions, investigations, audit logs, notifications, and live events.
Synthetic features add transaction source/scenario/ground truth provenance,
persisted `simulation_runs`, and a `model_candidates` registry. Alembic owns
these schema changes.

## Main customer flow

- `POST /api/v1/auth/register` registers a customer through the existing
  account-registration path.
- `POST /api/v1/transactions` initiates a transfer.
- `GET /api/v1/transactions/me` retrieves the authenticated customer's
  transaction history.
- Account endpoints provide the authenticated account and balance.

Customer UI never determines a fraud decision. It submits a transaction to
the backend.

## Staff flow

- `GET /api/v1/transactions/{transaction_id}/detail` returns stored decision,
  prediction, investigation, actor, and relationship history.
- `GET /api/v1/transactions/{transaction_id}/explanation` returns staff-only
  simple and technical explanations based on persisted evidence.
- `POST /api/v1/transactions/{transaction_id}/decision` approves or rejects
  through the transfer service.
- Staff authorization is enforced by backend role dependencies.

## Synthetic-data administration

All routes below require an administrator:

- `/api/v1/admin/simulation/customers`
- `/api/v1/admin/simulation/preview`
- `/api/v1/admin/simulation/bootstrap-history`
- `/api/v1/admin/simulation/start`, `/pause`, `/resume`, `/stop`, and status
- `/api/v1/admin/simulation/transactions/{id}/label`

Live runs are bounded, rate-limited, checkpointed to `simulation_runs`, and
use the regular transfer and AI path. Bootstrap history uses the transfer
service with audited synthetic provenance and balanced ledger postings, but
does not run live inference.

## Model lifecycle administration

Administrator-only endpoints are mounted under
`/api/v1/admin/model-lifecycle`: status, dataset preparation, candidate
training/evaluation, promotion, and rollback. Dataset and model files are
persisted under the backend storage/registry paths, while candidate metadata
and audit events are stored in the shared database.

## Deployment migration safety

Never run migrations against the mounted live database as a test. Before a
deployment upgrade, create a consistent SQLite backup (or database-native
backup for other engines), clone the database, run the full Alembic chain on
the clone, verify account/transaction counts and balances, then perform the
authorized deployment migration with a recovery plan. Do not reset or remove
Docker volumes.
