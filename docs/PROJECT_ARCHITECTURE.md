# Eagle Vision AI - Project Architecture

## Purpose and scope

Eagle Vision AI is an existing FastAPI application with two separate static
frontends: Vice Banks for customers and Eagle Vision for staff. Both apps call
the same `/api/v1` backend and use the same configured SQLAlchemy database.
This is a controlled synthetic-data demonstration, not a production banking
service.

## Runtime components

- `backend/app/main.py` mounts the API, `/health`, Vice Banks at `/`, and Eagle
  Vision at `/eagle/`.
- `backend/app/api/` contains authentication, account, transaction,
  investigation, admin, event, demo-scenario, synthetic-generator, and model
  lifecycle routes.
- `backend/app/services/` contains account creation, transfer and ledger
  handling, AI assessment coordination, explanations, generator orchestration,
  audited historical bootstrap, and candidate training workflows.
- `backend/ai_engine/` contains XGBoost preprocessing/inference, LSTM inference,
  graph analytics, behavioural features, and the hybrid decision engine.
- `backend/app/models/` defines users, accounts, transactions, ledger entries,
  predictions, investigations, audit events, generator runs, and model
  candidates.
- `backend/alembic/` owns schema evolution. Startup may apply migrations when
  `AUTO_CREATE_SCHEMA` is enabled.
- `frontend/vice_banks/` and `frontend/eagle-vision/` are separate applications
  served by the same backend.

## Transaction path

Vice Banks submits a transfer to `POST /api/v1/transactions`. The transaction
service validates accounts, amount, account status, available funds, and
idempotency. It gathers eligible completed history, calls the existing AI
assessment service, stores the prediction and decision, and performs balanced
ledger postings only for an approved transfer. Pending transfers reserve
funds; blocked and rejected transfers do not post money movement. Staff review
uses the existing transaction decision endpoint and audit trail.

The separately identified `DEMO_BOOTSTRAP` workflow is an audited historical
setup path. It uses the transfer service and balanced ledger postings but does
not run live inference; those records therefore have `INCOMPLETE` risk and
must not be presented as model decisions.

## Shared data and deployment

The application uses the configured database URL; the default is the
workspace's SQLite database. Docker Compose uses persistent storage mounts.
The demo deployment is a single backend serving both frontends. It does not
create a second transaction database.

Database revision must be checked before deploying migrations. The existing
mounted demo database has not been migrated as part of this work. Back up that
database and validate the migration chain on a clone before deployment.

## Trust boundaries

- Customer routes require customer authentication and do not return
  investigator-only model evidence.
- Generator and model lifecycle routes require the `ADMIN` role.
- Staff investigation routes require an authorized staff role.
- Synthetic origin, scenario, and any human-assigned ground truth are stored
  separately from model predictions.
- Model output is evidence, not ground truth. Training and promotion are
  separate administrator-controlled operations.

## Important limitations

This repository is a demonstration system. Synthetic balances and accounts
are not real funds. The existing XGBoost/LSTM artifacts and their measured
quality are not certified for financial decisions. Docker, live database
migrations, authenticated visual workflows, and production-grade availability
must be validated in the target environment before claiming deployment
readiness.
