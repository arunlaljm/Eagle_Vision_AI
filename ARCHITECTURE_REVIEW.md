# Architecture Review

## Current topology

```text
                         ┌───────────────────────────────────────┐
                         │ FastAPI (`backend/app/main.py`)         │
                         │ /api/v1 + SQLite + local artifacts      │
                         └──────────────────┬────────────────────┘
                                            │
              ┌─────────────────────────────┴─────────────────────────────┐
              │                                                           │
   Vice Banks static route loader                              Eagle Vision HTML pages
   mounted at `/` by FastAPI                                  not mounted; no API client
   (partly functional customer portal)                        (disconnected UI prototypes)
              │                                                           │
              └─────────────── same backend/database ─────────────────────┘
```

The intended shared backend is present, but the two frontends are not independently deployable applications. Only Vice Banks is served. Eagle Vision is an asset/prototype collection, so the required separation of branding and experience exists visually, not operationally.

## API inventory

Implemented API groups: `/auth` (register, login, current user); `/accounts` (self, lookup, recipient validation, admin list); `/transactions` (transfer, own history, staff list, staff decision, PaySim sample); `/investigations` (list, assignment, notes, timeline); `/notifications` (self/list/read); `/admin` (dashboard, network, master-admin controls); and `/admin/simulation` (start/pause/resume/stop/status).

Missing product APIs include Eagle Vision login/session flow, transaction-by-ID, RAG query, investigation report generation/download, model health/drift, analyst alert acknowledgement, account status/freeze, profile update, password reset/change, customer notification integration, support tickets, real-time events, and administrative pagination/search.

## Data model and workflow review

`User` has an optional one-to-one `Account`. `Transaction` references sender user/account, receiver account, optional deciding user, and has one-to-one `Prediction` and `Investigation` at database level. `Notification` and `AuditLog` reference users. The current database is at Alembic revision `c49d8a31e0f2`; read-only foreign-key validation returned no violations.

The service commits transfer creation, prediction, case creation, audit log, notifications, and balance mutations in one SQLAlchemy transaction. Low/complete transfers debit and credit atomically in code; high risk is blocked without a balance mutation; review records are later posted only when a staff decision approves them. Current data shows no negative balance or malformed status/risk combination.

## Detailed findings

| ID | File path | Current implementation | Identified problem | Severity | Recommended solution |
|---|---|---|---|---|---|
| AR-01 | `backend/app/main.py`; `frontend/eagle-vision/` | FastAPI mounts `frontend/vice_banks` at `/`; Eagle Vision has no mount/route. | Only one frontend is deployable. The investigator product is absent from the running architecture. | Critical | Add a separately buildable/servable Eagle frontend and configure a defined staff origin/base path. |
| AR-02 | `frontend/eagle-vision/**/*.html` | The pages have local DOM event handlers only. | No staff authentication or backend integration exists despite visual investigation, decision, graph, RAG, report, and model-control interfaces. | Critical | Define a staff BFF/API-client layer, use only server data, and enforce roles on every action. |
| AR-03 | `frontend/README.md`; `DEVELOPMENT_PROGRESS.md`; `frontend/eagle-vision/` | Docs describe React, TypeScript, Vite, npm builds, and a port 5173 application. | Required project/build files are absent, so documentation and deployment instructions are not reproducible. | High | Correct docs or commit the actual application, lockfile, build configuration, and output-verification steps. |
| AR-04 | `backend/app/core/config.py`; `backend/.env.example` | The default database path is absolute, but the example environment overrides it with a relative SQLite URL. | Effective database and PaySim paths depend on process working directory. | Medium | Resolve all configured local paths against `BACKEND_DIR` before engine/service creation, or require absolute deployment paths. |
| AR-05 | `backend/app/database/database.py`; `backend/app/main.py` | Startup may create directories/tables when `AUTO_CREATE_SCHEMA=true`; current environment enables it. | Deployment startup can mutate schema outside Alembic governance. | High | Disable automatic schema creation outside isolated development; require Alembic revision verification at deploy time. |
| AR-06 | `backend/app/services/live_simulation.py` | A process-local singleton starts an asyncio task and stores run state in memory. | Simulation state is lost on restart, not shared across workers, and has no durable job/audit lifecycle. | Medium | Keep it demo-only or move runs to durable, authenticated job orchestration with persisted state. |
| AR-07 | `backend/app/api/admin.py` | `/admin/network` synchronously recomputes NetworkX analysis from up to 2,000 completed records. | It has no pagination, caching, execution budget, or job isolation; graph cycles can create latency/resource pressure. | High | Bound and profile the work, cache/materialize results, and make expensive analysis asynchronous. |
| AR-08 | `backend/app/api/transactions.py`; `investigations.py`; `notifications.py`; `accounts.py` | List endpoints return all eligible rows. | No pagination, bounded filtering, query caps, or stable cursoring is provided. | Medium | Add validated pagination and indexes/filters designed for investigator scale. |
| AR-09 | `backend/app/models/*.py`; `backend/alembic/versions/*.py` | Status, role, risk level, type, and amount rules are mostly enforced in application code/Pydantic. | Database constraints do not guard enum domains, non-negative balances, or positive amounts against non-API writes. | Medium | Add database check constraints and an auditable posting invariant in a migration. |
| AR-10 | `backend/app/services/transaction_service.py` | Pending transfers do not reserve funds; approval rechecks balance and daily limit. | Multiple review transfers may be accepted but later become impossible to approve. This is a business-state ambiguity, not an atomic balance bug. | High | Introduce a pending exposure/reservation ledger or make non-reserved review submissions explicitly non-payments. |
| AR-11 | `backend/app/services/transaction_service.py`; `backend/app/api/transactions.py` | A `BLOCKED` transaction creates an investigation, but only `UNDER_REVIEW` is decidable. | Staff cannot approve/release a blocked transaction after case work; the open case has no outcome route. | Medium | Explicitly choose irreversible block or add a safeguarded override/escalation workflow with dual control. |
| AR-12 | `backend/app/services/customer_ecosystem_service.py`; `backend/storage/simulated_customer_credentials.csv` | Simulation provisioning writes a local credential CSV in addition to hashed DB credentials. | Service-layer simulation provisioning has insecure side effects and couples runtime identity creation to local secret storage. | High | Remove plaintext file persistence; provide a controlled demo-only provisioning process and explicit credential delivery mechanism. |
| AR-13 | `backend/ai_engine/_init_.py`; `backend/ai_engine/*/_init_.py`; `backend/tests/_init_.py` | Several intended package initializers are misspelled `_init_.py`. | Python namespace-package behavior currently masks the issue, but packaging, discovery, and tooling are fragile. | Medium | Correct package init names as a deliberate refactor and verify import/package behavior in CI. |

## Decision and balance conclusion

For the implemented customer route, the decision state is correctly mapped in code and corroborated by the current database: `COMPLETED` rows are low risk, `BLOCKED` rows are high risk, and `UNDER_REVIEW` rows are medium or incomplete. Automatic low-risk completion does not populate `decided_at`, whereas a staff approval does. This is internally consistent. The unresolved design gap is funding exposure for many concurrent pending reviews, not an observed negative-balance defect.
