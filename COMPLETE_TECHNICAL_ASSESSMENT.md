# Eagle Vision AI and Vice Banks
# Complete Technical Assessment and Missing Features

This combined report is the single-file copy of the project assessment, architecture review, AI integration review, security review, bugs and missing features, and implementation roadmap.

## Scope and confidence

This assessment is read-only. The requested `D:\FinSight AI` directory was not present; the project assessed is `D:\Eagle Vision ai`, which contains the Eagle Vision migration. No application source, database rows, model artifacts, or credentials were changed, and no model was retrained.

Evidence collected includes source-path tracing, schema and migration review, read-only SQLite integrity queries, artifact checks, static syntax/dependency checks, and safe tests. `143` Python files parsed without syntax errors; `pip check`, PaySim sampling tests (3), and real XGBoost/LSTM inference passed. The broad API test module was started against an in-memory database but did not complete its first test after two minutes and was cancelled; its historical “passed” claim was not treated as current proof.

## Executive assessment

| Area | State | Evidence |
|---|---|---|
| FastAPI/SQLite backend | Implemented for the simulation | Auth, account, transfer, decision, investigation, notification, admin, and simulation routers are mounted in `backend/app/main.py`. |
| Vice Banks customer portal | Partially implemented, with genuine core integration | Login, registration, account, history, and transfer pages call `/api/v1`. Several other pages are static demos. |
| Eagle Vision investigator portal | Not implemented as an application | Thirteen standalone HTML prototypes exist, but none makes an API, WebSocket, or event-stream call; no entry page, package manifest, build, or FastAPI mount exists. |
| XGBoost/LSTM/graph fraud path | Implemented and reached by real stored transactions | `create_transfer()` calls `assess_transaction()`; read-only DB review found 200 predictions for 200 transactions. |
| Hybrid decisions and balances | Implemented for simulation, with policy gaps | Low/complete transfers post balances; high are blocked; incomplete/medium are held for review. Status/risk combinations in the current DB are consistent. |
| RAG and SHAP | Source/artifacts exist but not integrated with the product workflow | No RAG API exists and all persisted decisions have a null RAG result. SHAP has no runtime caller. |
| Production readiness | Not ready | Security, deployment, observability, frontend separation, model governance, and real-time controls are incomplete. |

The main missing product is the operational Eagle Vision staff application. Vice Banks has working backend connections for sign-in, registration, account information, transaction history, and customer transfers. Several other Vice Banks pages show controls or success messages without persisting changes. The actual transaction path does use the saved XGBoost and LSTM models, a NetworkX graph assessment, and a hybrid decision engine.

## Verified transaction and balance workflow

```text
Vice Banks transfer form
  -> POST /api/v1/transactions
  -> create_transfer()
  -> assess_transaction()
     -> saved XGBoost + saved LSTM + NetworkX + HybridDecisionEngine
  -> Transaction + Prediction persisted atomically
  -> LOW/complete: balances post, COMPLETED
     HIGH/complete: balances unchanged, BLOCKED
     MEDIUM or incomplete: balances unchanged, UNDER_REVIEW
  -> case, notifications, and audit row for review/block outcomes
```

The current read-only SQLite database contains 200 transactions and 200 predictions: 48 `COMPLETED`/`LOW`, 13 `BLOCKED`/`HIGH`, and 139 `UNDER_REVIEW` (81 `INCOMPLETE`, 58 `MEDIUM`). There are 152 open investigations, one for every blocked/review transaction. Foreign-key validation passed, none of the accounts has a negative balance, and no persisted transaction violates the coded status/risk mapping. The 48 completed entries have no `decided_at`, which is correct for automatic low-risk completion rather than staff adjudication.

Customer transfers sent through the implemented Vice Banks form reach the AI path. Eagle Vision cannot investigate or decide them because its UI is disconnected. The unresolved transaction design gap is that pending transfers do not reserve funds, so multiple pending amounts may later exceed the balance available for approval.

## Current architecture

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

The intended shared backend is present, but the two frontends are not independently deployable applications. Only Vice Banks is served. Eagle Vision is an asset/prototype collection, so separation exists visually, not operationally.

## API inventory

Implemented API groups: `/auth` (register, login, current user); `/accounts` (self, lookup, recipient validation, admin list); `/transactions` (transfer, own history, staff list, staff decision, PaySim sample); `/investigations` (list, assignment, notes, timeline); `/notifications` (self/list/read); `/admin` (dashboard, network, master-admin controls); and `/admin/simulation` (start/pause/resume/stop/status).

Missing product APIs include Eagle Vision login/session flow, transaction-by-ID, RAG query, investigation report generation/download, model health/drift, analyst alert acknowledgement, account status/freeze, profile update, password reset/change, customer notification integration, support tickets, real-time events, and administrative pagination/search.

## Findings register

| ID | File path | Current implementation | Identified problem | Severity | Recommended solution |
|---|---|---|---|---|---|
| PA-01 | `D:\FinSight AI`; `D:\Eagle Vision ai` | The requested root is absent; the latter is the only matching project. | Tooling and documentation still refer to the old path, making setup and assessment targets ambiguous. | Medium | Select one canonical repository root and update all runbooks and scripts in one change set. |
| PA-02 | `frontend/eagle-vision/`; `backend/app/main.py` | Eagle Vision is a set of 13 HTML visual prototypes. FastAPI mounts only `frontend/vice_banks` at `/`. | The investigator/admin product is neither served nor integrated; it cannot fulfil its stated role. | Critical | Build or restore the Eagle application entrypoint and connect it to authenticated staff APIs before presenting it as operational. |
| PA-03 | `frontend/eagle-vision/**/*.html` | Static client-side interactions alter only the DOM. | Dashboard counts, alerts, cases, model health, RAG chat, reports, account freeze, and decisions shown there are not database-backed. | Critical | Replace fixture/UI-only behavior with API clients and explicit unavailable states until each backend capability exists. |
| PA-04 | `frontend/vice_banks/vice_banks_*` | Auth, account, dashboard, history, and transfer screens call the backend. | Several other pages are static demos and can imply state changes that never persist. | High | Clearly label unavailable capabilities; later add narrowly scoped APIs and tests before enabling controls. |
| PA-05 | `backend/app/services/transaction_service.py`; `backend/app/services/transaction_ai_service.py` | Transfers are AI-assessed and prediction records are stored. | The review policy permits unreserved pending transfers whose aggregate value can exceed the balance. | High | Adopt an explicit funds-hold/reservation model or clearly queue without a payment promise and enforce a pending-exposure limit. |
| PA-06 | `backend/ai_engine/decision_engine/rag_integration.py`; `backend/app/api/` | RAG modules, FAISS artifacts, and a local Ollama adapter exist. | There is no RAG/investigation-report route or transaction call path; current persisted decisions have no RAG evidence. | High | Introduce authenticated staff-only RAG/report APIs with evidence provenance, health checks, timeouts, and human-review controls. |
| PA-07 | `frontend/README.md`; `DEVELOPMENT_PROGRESS.md`; `frontend/eagle-vision/` | Docs claim React/TypeScript/Vite applications and completed builds. | There is no `package.json`, lockfile, source application, `dist`, or Node dependency directory for Eagle Vision. Documentation is materially inaccurate. | High | Reconcile claims with the checked-in project; maintain reproducible build manifests and test evidence. |
| PA-08 | project root | No `.git`, container definition, CI workflow, dependency lockfile, or deployment topology was found. | The system is not reproducible or release-governed. | High | Place the project under version control; add locked dependency manifests, CI quality/security checks, and environment-specific deployment configuration. |
| PA-09 | `backend/storage/eagle_vision.db` | Current persisted records are relationally consistent. | SQLite plus local filesystem storage is suitable for a demo, not a concurrent or tamper-resistant banking/fraud system. | High | Keep it explicitly simulation-only; plan managed transactional storage, backups, access control, and immutable/auditable event handling before any broader use. |
| AR-01 | `backend/app/main.py`; `frontend/eagle-vision/` | FastAPI mounts `frontend/vice_banks` at `/`; Eagle Vision has no mount/route. | Only one frontend is deployable. The investigator product is absent from the running architecture. | Critical | Add a separately buildable/servable Eagle frontend and configure a defined staff origin/base path. |
| AR-02 | `frontend/eagle-vision/**/*.html` | The pages have local DOM event handlers only. | No staff authentication or backend integration exists despite visual investigation, decision, graph, RAG, report, and model-control interfaces. | Critical | Define a staff API-client layer, use only server data, and enforce roles on every action. |
| AR-03 | `frontend/README.md`; `DEVELOPMENT_PROGRESS.md`; `frontend/eagle-vision/` | Docs describe React, TypeScript, Vite, npm builds, and a port 5173 application. | Required project/build files are absent, so documentation and deployment instructions are not reproducible. | High | Correct docs or commit the actual application, lockfile, build configuration, and output-verification steps. |
| AR-04 | `backend/app/core/config.py`; `backend/.env.example` | The default database path is absolute, but the example environment overrides it with a relative SQLite URL. | Effective database and PaySim paths depend on process working directory. | Medium | Resolve configured local paths against `BACKEND_DIR` or require absolute deployment paths. |
| AR-05 | `backend/app/database/database.py`; `backend/app/main.py` | Startup may create directories/tables when `AUTO_CREATE_SCHEMA=true`; current environment enables it. | Deployment startup can mutate schema outside Alembic governance. | High | Disable automatic schema creation outside isolated development; require Alembic revision verification at deploy time. |
| AR-06 | `backend/app/services/live_simulation.py` | A process-local singleton starts an asyncio task and stores run state in memory. | Simulation state is lost on restart, not shared across workers, and has no durable job/audit lifecycle. | Medium | Keep it demo-only or move runs to durable, authenticated job orchestration with persisted state. |
| AR-07 | `backend/app/api/admin.py` | `/admin/network` synchronously recomputes NetworkX analysis from up to 2,000 completed records. | It has no pagination, caching, execution budget, or job isolation; graph cycles can create latency/resource pressure. | High | Bound and profile the work, cache/materialize results, and make expensive analysis asynchronous. |
| AR-08 | `backend/app/api/transactions.py`; `investigations.py`; `notifications.py`; `accounts.py` | List endpoints return all eligible rows. | No pagination, bounded filtering, query caps, or stable cursoring is provided. | Medium | Add validated pagination and indexes/filters designed for investigator scale. |
| AR-09 | `backend/app/models/*.py`; `backend/alembic/versions/*.py` | Status, role, risk level, type, and amount rules are mostly enforced in application code/Pydantic. | Database constraints do not guard enum domains, non-negative balances, or positive amounts against non-API writes. | Medium | Add database check constraints and an auditable posting invariant in a migration. |
| AR-10 | `backend/app/services/transaction_service.py` | Pending transfers do not reserve funds; approval rechecks balance and daily limit. | Multiple review transfers may be accepted but later become impossible to approve. | High | Introduce a pending exposure/reservation ledger or make non-reserved review submissions explicitly non-payments. |
| AR-11 | `backend/app/services/transaction_service.py`; `backend/app/api/transactions.py` | A `BLOCKED` transaction creates an investigation, but only `UNDER_REVIEW` is decidable. | Staff cannot approve/release a blocked transaction after case work; the open case has no outcome route. | Medium | Explicitly choose irreversible block or add a safeguarded override/escalation workflow with dual control. |
| AR-12 | `backend/app/services/customer_ecosystem_service.py`; `backend/storage/simulated_customer_credentials.csv` | Simulation provisioning writes a local credential CSV in addition to hashed DB credentials. | Service-layer simulation provisioning has insecure side effects and couples runtime identity creation to local secret storage. | High | Remove plaintext file persistence; provide a controlled demo-only provisioning process and explicit credential delivery mechanism. |
| AR-13 | `backend/ai_engine/_init_.py`; `backend/ai_engine/*/_init_.py`; `backend/tests/_init_.py` | Several intended package initializers are misspelled `_init_.py`. | Python namespace-package behavior currently masks the issue, but packaging, discovery, and tooling are fragile. | Medium | Correct package init names as a deliberate refactor and verify import/package behavior in CI. |
| AI-01 | `backend/app/services/transaction_service.py`; `backend/app/services/transaction_ai_service.py` | Customer transfers call XGBoost, LSTM, graph, and hybrid code and persist results. | This is functional for the simulation, but it is synchronous within a money-transfer request and has no inference latency/SLO protection. | High | Measure p95/p99 latency; use bounded worker execution, timeouts, model warm-up, and a documented fail-safe policy. |
| AI-02 | `backend/ai_engine/decision_engine/ml_dl_integration.py`; `backend/app/services/transaction_service.py` | LSTM needs nine prior sender transactions; otherwise hybrid assessment is incomplete and requires review. | 81/200 current transactions are warm-up reviews. The policy is safe but will cause large review queues for new/low-volume customers. | High | Keep fail-closed behavior, but design an approved cold-start policy and review capacity/SLA; do not silently substitute a score. |
| AI-03 | `backend/app/services/transaction_service.py` | Live `step` is incremented per sender and graph history combines transactions from all senders. | PaySim `step` is global simulated time. Per-sender counters collide across accounts and distort model feature distribution and rapid-flow timing semantics. | High | Introduce a global event sequence/timestamp feature pipeline that is versioned and validated against training feature definitions. |
| AI-04 | `backend/ai_engine/decision_engine/hybrid_engine.py` | ML thresholds of 0.5/0.8 and graph thresholds of 30/60 are code constants. | No calibration artifact, approved policy version, monitoring, or model-performance evidence binds these thresholds to the stored models. | High | Externalize versioned policy configuration, document validation metrics/operating points, and require approval/change audit. |
| AI-05 | `backend/ai_engine/ml/predict.py`; `saved_models/xgboost_pipeline.pkl`; `backend/ai_engine/dl/predict_anomaly.py`; `backend/saved_models/` | XGBoost artifact is loaded from root `saved_models`; LSTM/scaler/threshold are loaded from `backend/saved_models`. | Artifact locations are split, unversioned, and lack checksum/compatibility metadata. Deployments can drift or partially update. | High | Use one immutable model registry/layout with manifest, hash, feature schema, training data/version, and compatibility checks. |
| AI-06 | `backend/ai_engine/rag/rag_pipeline.py`; `backend/ai_engine/decision_engine/rag_integration.py`; `backend/app/api/` | FAISS, metadata, retrievers, Ollama adapter, and an integration class exist. | No route calls RAG. Every current decision stores `rag_result: null`; Ollama availability/model installation is not health-checked by the service. | High | Expose RAG only to authenticated staff, retrieve evidence independently of risk decisions, add timeout/availability handling and source-verification UI. |
| AI-07 | `backend/ai_engine/ml/explain.py`; `backend/requirements.txt` | SHAP explanation functions exist and the current virtual environment has SHAP installed. | SHAP is neither imported by the application nor exposed through an endpoint; it is absent from `requirements.txt`, so a clean install is not reproducible. | Medium | Either integrate a bounded, authorized explanation workflow or remove/retire it; declare and pin any required package. |
| AI-08 | `backend/ai_engine/graph/graph_analysis.py`; `rapid_money_flow.py`; `cycle_detection.py` | Every transfer analyzes completed history plus the current transaction. | Graph scoring is heuristic, expensive, and recomputed online. It lacks data freshness/model version beyond a descriptive string. | High | Materialize graph features on a controlled cadence, persist analysis version/input window, and keep online decisions within tested resource limits. |
| AI-09 | `backend/ai_engine/dl/graph_risk_scoring.py`; `backend/ai_engine/graph/graph_risk_scoring.py` | Two near-duplicate graph-risk modules exist; production imports the `graph` version. | Duplicate logic can diverge and obscures the authoritative implementation. | Medium | Consolidate after regression tests establish exact expected behavior and remove the unused copy. |
| AI-10 | `backend/tests/test_xgboost.py`; `backend/test_logistic_regression` | Training scripts load the full PaySim dataset, train, and save artifacts. | These files are named as tests but retrain/overwrite saved models if executed. They are unsafe for routine test discovery and conflict with the no-retrain requirement. | High | Move them to explicit training commands, add write safeguards/versioned outputs, and keep test suites inference-only. |
| AI-11 | `backend/ai_engine/ml/evaluate.py`; `backend/ai_engine/ml/train_model.py`; `reports/` | Evaluation functions print metrics during ad-hoc training. | No persisted model card, calibration evidence, test-set metrics, drift baseline, fairness review, or promotion record was found. UI performance figures are static. | High | Produce versioned model-evaluation reports and governance artifacts before any risk policy is relied on. |
| AI-12 | `backend/ai_engine/rag/document_ingestion.py`; `embedding_engine.py`; `vector_store.py` | Ingestion overwrites shared `rbi_*` artifacts; a backup directory exists. | No immutable corpus version, embedding model revision lock, source approval manifest, or ingestion audit trail is enforced. | Medium | Version corpus/index artifacts and record document hashes, chunking parameters, embedding model revision, and approver. |
| SE-01 | `saved_models/xgboost_pipeline.pkl`; `backend/saved_models/lstm_autoencoder_real.pth`; `backend/app/services/transaction_ai_service.py`; `backend/ai_engine/**/predict*.py` | Model files are loaded by `joblib.load()` and `torch.load()`. Windows ACLs grant `Authenticated Users` Modify rights to those files. | A local authenticated user can replace trusted serialized artifacts. Pickle-compatible loads can lead to arbitrary code execution; altered models can subvert decisions. | Critical | Restrict artifact directories to the service identity and administrators; verify signed/hash manifests; prefer safe loading modes/formats where feasible. |
| SE-02 | `backend/storage/eagle_vision.db`; `backend/storage/simulated_customer_credentials.csv` | Windows ACLs grant `Authenticated Users` Modify rights; the CSV has a plaintext `password` column and currently contains nine rows. | Users can alter balances, audit data, accounts, and simulations; plaintext credentials are readable by standard local users. | Critical | Remove/rotate demo credentials, restrict DB/storage ACLs, and separate service data from user-writable project folders. |
| SE-03 | `backend/app/api/auth.py`; `backend/app/main.py` | Login and registration are public with no rate limiting, lockout, CAPTCHA, IP/device protection, or abuse telemetry. | Credential stuffing, password guessing, and registration/resource abuse are unmitigated. | High | Add rate limits and progressive backoff at a trusted edge, audit failed attempts, and implement appropriate account recovery/MFA. |
| SE-04 | `frontend/vice_banks/vice_banks_sign_in_sign_up/code.html` | The sign-in page pre-populates and displays a fixed password-like demo value in HTML. | Publicly visible default credentials normalize unsafe password reuse and may be mistaken for a valid account secret. | High | Remove visible/default passwords; make demo access explicitly provisioned, disposable, and server-controlled. |
| SE-05 | `backend/app/api/accounts.py` | Any authenticated user can call recipient lookup and receive another active account's account number, UPI ID, username, and display name. | This is account/identity enumeration and privacy exposure, amplified by predictable UPI handles. | High | Return minimum confirmation data only after a transfer intent; rate-limit lookup; use privacy-preserving payee verification. |
| SE-06 | `frontend/vice_banks/index.html`; all standalone HTML pages | Tailwind CDN and Google Fonts are loaded remotely; no CSP, SRI, security headers, or self-hosted assets policy is configured. | Third-party supply-chain/privacy exposure and an unnecessarily permissive browser execution surface. | High | Bundle/self-host assets, add CSP and standard security headers, use SRI where external resources are unavoidable, and test CSP in CI. |
| SE-07 | `frontend/vice_banks/vice_banks_sign_in_sign_up/code.html`; other Vice pages | The bearer token is stored in `sessionStorage`. | Any successful same-origin XSS can exfiltrate a live token; no token rotation/revocation/session inventory exists. | Medium | Eliminate XSS sinks with CSP; choose an explicit session strategy, short expiry/refresh, revocation/session tracking, and logout-all controls. |
| SE-08 | `backend/app/main.py`; `backend/app/core/config.py`; `backend/.env` | CORS supports local development origins and automatic schema creation is currently enabled. | Development configuration can be deployed accidentally; startup mutates persistence without migration review. | High | Use separate environment profiles, production startup checks, `AUTO_CREATE_SCHEMA=false`, and a deployment-only migration step. |
| SE-09 | `backend/app/models/audit_log.py`; `backend/app/services/*.py`; SQLite storage | Audit rows exist for key actions, but live DB and audit files are writable by ordinary local users. | Audit evidence is mutable and incomplete for security events (login failures, token issuance, model/artifact changes). | High | Send append-only audit events to protected storage; include authentication, authorization, model/version, and administrative actions. |
| SE-10 | `backend/app/api/transactions.py`; `investigations.py`; `admin.py` | Staff authorization is checked server-side and token roles are not trusted over the current DB user record. | Fine-grained permissions, dual control, justification policy, and override workflow do not protect sensitive decisions. | Medium | Introduce capability/permission policies, dual approval for exceptional actions, and immutable case decision rationale. |
| SE-11 | `backend/requirements.txt` | Dependencies are unpinned; there is no lockfile, SBOM, vulnerability scan, or CI enforcement. | Builds are non-reproducible and supply-chain updates are uncontrolled. | High | Pin/lock dependencies, generate an SBOM, scan dependencies in CI, and maintain an update/review policy. |
| SE-12 | `backend/app/main.py`; `frontend/vice_banks/index.html` | No HTTP security-header middleware or transport/deployment policy is present. | HTTPS enforcement, HSTS, clickjacking protection, MIME sniffing prevention, referrer policy, and cache directives are absent. | High | Configure headers and TLS at a reverse proxy/application layer; test them as deployment controls. |
| SE-13 | `backend/app/services/customer_ecosystem_service.py` | Simulation accounts and passwords can be generated during admin simulation start. | An admin endpoint creates credentials and writes them in plaintext as a side effect; this expands the impact of an admin token. | High | Separate restricted demo provisioning from live simulation control and avoid password generation/storage in runtime web requests. |
| BM-01 | `frontend/eagle-vision/**/*.html`; `backend/app/main.py` | Investigator pages are visual standalone documents and are not served by FastAPI. | Eagle Vision cannot authenticate staff, display live cases, call decisions, show real graph data, or investigate anything. | Critical | Implement a genuine standalone staff frontend with an entrypoint, build manifest, auth guard, API client, and backend integration tests. |
| BM-02 | `frontend/eagle-vision/02._investigator_login/code.html` | The login form toggles password visibility and prevents default submission. | Staff sign-in is non-functional and does not call `/auth/login`. | Critical | Connect it to a dedicated staff login flow using the existing backend, then enforce role routing. |
| BM-03 | `frontend/eagle-vision/04._live_transaction_monitoring/code.html`; `08._investigation_center/code.html`; `09._ai_investigation_assistant/code.html` | Transactions, case notes, RAG replies, and monitoring controls are local demo content. | Visual operational claims can mislead users; none changes or reads backend state. | Critical | Back every displayed datum/action with authorized API calls, or mark page/function unavailable. |
| BM-04 | `frontend/vice_banks/vice_banks_notifications/code.html` | “Mark all read” removes dots from static HTML. | It does not call `/notifications/me` or mark records read. | High | Load user notifications and call the existing per-notification read endpoint. |
| BM-05 | `frontend/vice_banks/vice_banks_profile/code.html` | Save only unhides a success message. | Profile preferences are not persisted and no profile update API exists. | Medium | Add validated profile/preferences schema, endpoint, audit behavior, and user-facing error states. |
| BM-06 | `frontend/vice_banks/vice_banks_security/code.html`; `backend/app/api/` | Freeze toggles/sessions/revocation are UI-only. | The interface advertises controls that cannot change account status or revoke sessions. | High | Remove/label simulated controls until account-status and session-management flows are designed and secured. |
| BM-07 | `frontend/vice_banks/vice_banks_help_support/code.html`; `backend/app/api/` | Support form displays a fabricated ticket success. | Customer support/dispute requests are not persisted or handled. | Medium | Add a bounded, authenticated ticket/dispute workflow or remove the submission claim. |
| BM-08 | `backend/app/services/transaction_service.py` | Review transactions leave balances unchanged until approval. | A customer can submit multiple unreserved reviews based on the same apparent available balance; later approvals may fail. | High | Reserve funds or cap pending exposure; communicate the exact customer-facing settlement state. |
| BM-09 | `backend/app/services/transaction_service.py`; `backend/app/api/transactions.py` | Blocked transactions open cases but cannot be decided through the decision endpoint. | Case workflow does not support a final resolution or controlled override for a blocked case. | Medium | Either close blocked cases automatically with a rationale, or add an explicit escalation/override state machine. |
| BM-10 | `backend/app/models/*.py`; `backend/alembic/versions/*.py` | Status and monetary invariants are largely validated in Python. | Direct DB writes can introduce invalid status/amount/balance domains; there is no explicit immutable double-entry posting table. | High | Add DB checks and a posting/hold/reversal ledger with reconciliation tests. |
| BM-11 | `backend/app/api/admin.py`; `backend/app/api/transactions.py` | Staff gets unbounded lists and synchronous graph analysis. | Operational scale will create long responses and expensive requests without a real-time/eventing architecture. | High | Paginate, filter, cache/materialize analytics, and move long tasks to jobs. |
| BM-12 | `backend/app/api/` | No RAG, report, model performance, alert acknowledgement, freeze, password-reset, or WebSocket endpoints exist. | Major dashboard/product capabilities are missing rather than partially wired. | High | Treat them as planned scope; implement API contracts first, then UI. |
| BM-13 | `backend/tests/test_xgboost.py`; `backend/test_logistic_regression` | Files presented as tests retrain models and write artifacts. | Running the test suite can overwrite model outputs, invalidating reproducibility and governance. | High | Rename/move to explicit training jobs; enforce read-only test fixtures and prevent artifact writes in CI. |
| BM-14 | `backend/tests/test_full_system.py` | The script writes `storage/reports/full_system_integration_report.pdf`. | It is an integration generator, not a safe test; it cannot be included in a read-only validation suite. | Medium | Redirect outputs to a temporary directory and assert no project artifact is modified. |
| BM-15 | `backend/app/api/admin.py` | `hash_password` is imported twice. | Small duplication signals insufficient linting; broader duplicate modules exist. | Low | Enable formatter/linter/import checks and remove dead imports. |
| BM-16 | `backend/ai_engine/dl/graph_risk_scoring.py`; `backend/ai_engine/graph/graph_risk_scoring.py`; `backend/saved_models`; `saved_models` | Duplicate graph scorer and duplicate/split artifacts exist. | Ownership of production code and artifacts is ambiguous. | Medium | Consolidate under a single versioned AI package/artifact registry after regression comparison. |
| BM-17 | `backend/ai_engine/_init_.py`; child `_init_.py` files | Misspelled initializer filenames are present. | Imports depend on namespace package behavior and are fragile under packaging/test tooling. | Medium | Correct names in a tested packaging cleanup. |
| BM-18 | `frontend/README.md`; `DEVELOPMENT_PROGRESS.md` | Docs state both frontends were Vite/TypeScript built and browser/API tested. | Filesystem evidence contradicts this for Eagle Vision; test claims are not trustworthy as release evidence. | High | Replace claims with verified command outputs tied to revision/commit and preserve build manifests. |
| BM-19 | `backend/app/services/account_service.py`; `transaction_simulation_service.py` | Account balances/scenarios depend on only the first 100,000 PaySim rows. | Registration and scenario availability fail if the large local dataset is absent; no operational data availability check exists. | Medium | Make data readiness explicit at startup/admin health and decouple demo balance generation from an unvalidated local CSV where appropriate. |
| BM-20 | `backend/app/api/transactions.py`; `frontend/vice_banks/vice_banks_transfer_money/code.html` | A PaySim sample endpoint exists, but the form lets a user type an arbitrary amount and does not use the sample. | PaySim scenario behavior is not connected to the actual submitted transaction. | Low | Either surface/use the sample intentionally or remove the unused endpoint/UI expectation. |

## AI integration details

`frontend/vice_banks/vice_banks_transfer_money/code.html` sends a customer transfer to `POST /api/v1/transactions`. The router invokes `create_transfer()` in `backend/app/services/transaction_service.py`, which creates a processing transaction, calls `assess_transaction()`, persists a `Prediction`, then applies the hybrid result.

`assess_transaction()` constructs `TransactionInput` objects and calls `MLDLIntegration.predict()` plus `GraphRiskIntegration.analyze()`. It passes those results to `HybridDecisionEngine.assess()`. A safe direct integration test loaded the stored XGBoost pipeline and LSTM weights/scaler and successfully executed both inference paths. The current database shows 119 complete ML/DL/graph assessments and 81 LSTM-warm-up incomplete assessments; those incomplete transactions remained under review.

The hybrid engine does not average signals. It blocks high risk when ML probability is high, graph score is high, or moderate ML and LSTM anomaly coincide; it marks medium risk for moderate signals and automatically completes only a complete low-risk assessment. RAG is described as supporting context rather than a numeric signal, but is never supplied to this engine in the product path.

The accurate product description is: **a simulation-only, multi-signal fraud triage pipeline with real stored-model inference, not a calibrated production fraud model or an integrated RAG investigation system.**

## Authentication and security strengths

- Password composition/length validation and Argon2 hashing are implemented.
- JWTs require a configured secret of at least 32 characters and have a 30-minute default lifetime.
- Each protected request resolves the user from the database and rejects inactive accounts; authorization uses current DB role, not the JWT role claim alone.
- Customer account access is owner-checked; staff operations have role checks; master-admin actions require an additional persisted flag.
- Configured CORS contains six local origins and no wildcard.

These foundations do not address writable model/database files, exposed plaintext demo credentials, abuse protection, or deployment hardening.

## Features that need to be added

### Eagle Vision investigator/admin application

1. A real frontend entrypoint, build manifest, and independent deployment/serve path.
2. Staff sign-in wired to backend authentication, staff role enforcement, session handling, and logout.
3. API-backed live transaction monitoring, search, filters, pagination, and transaction detail.
4. Investigator case queue, case assignment, case notes, audit timeline, and decision controls.
5. Approve/reject flows wired to the existing decision endpoint with rationale and refreshed balances/status.
6. API-backed account intelligence and graph views using the existing network endpoint.
7. Real notifications and acknowledgement state.
8. Real admin dashboard data, simulation control/status, and permission-aware actions.
9. Model health/performance screens backed by model metadata and measured metrics rather than static figures.
10. RAG investigation query and evidence display with source/page citations, explicit availability state, and human review.
11. Report generation, persistence, and secure download with provenance.
12. Real-time events or clearly specified polling for transaction/case updates.

### Vice Banks customer application

1. Backend-backed notifications and mark-read behavior.
2. Profile update/preferences API and persistent success/error states.
3. Account freeze/status and session/revocation APIs for security controls.
4. Support/dispute ticket creation and a truthful ticket lifecycle.
5. Remove visible sample passwords and fabricated operational claims.
6. Decide whether customer transfer UX should use PaySim samples; currently the sample endpoint is not connected to the typed transfer form.

### Shared backend and financial workflow

1. A defined hold/reservation or pending-exposure policy for under-review transactions.
2. Explicit resolution/escalation policy for blocked cases.
3. Database constraints and a posting/hold/reversal ledger with reconciliation.
4. Pagination, bounded query filters, and asynchronous handling for expensive graph work.
5. Rate limiting, failed-login telemetry, session revocation, and stronger account/privacy protections.
6. Durable simulation job state and deployment-grade persistence if the application scope expands beyond a local demo.
7. Separate environment profiles and migration-only schema changes outside development.
8. Reproducible dependency and deployment manifests, CI, and accurate documentation.

### AI, RAG, and governance

1. Feature/time semantics aligned between PaySim training and live transactions; current `step` is per-sender, unlike PaySim's global simulation step.
2. Versioned model artifacts, hashes, feature schema, training metadata, and decision-policy versions.
3. Threshold calibration, model cards, evaluation evidence, drift monitoring, and a human-approved promotion/rollback path.
4. Bounded inference latency and explicit cold-start policy; 81/200 stored transactions were held because LSTM history was insufficient.
5. Staff-only RAG integration with Ollama health checks, timeouts, corpus versioning, source provenance, and review.
6. SHAP integration or retirement; current explanation code is unused and SHAP is missing from the declared requirements.
7. Consolidation of duplicate graph-risk code and split artifact directories.

## Recommended implementation roadmap

### Phase 0 — Contain critical local risk

Restrict model, database, and storage ACLs to a service identity and administrators. Remove and rotate plaintext demo credentials. Verify model/index integrity through manifests before any application work. Exit when a standard local account cannot read credentials or modify service state and artifacts.

### Phase 1 — Establish a reproducible baseline

Choose one canonical root, establish version control, pin dependencies, add CI, correct the frontend/development documentation, and separate training commands from safe inference tests. Exit when a clean environment can build both frontends and backend without rewriting model artifacts.

### Phase 2 — Make both applications operational and separate

Create independent frontend entrypoints and routing for staff and customer experiences. Start Eagle Vision with staff sign-in, case list, transaction detail, decision, and timeline; then connect notifications, graph, dashboard, and admin simulation. Connect Vice Banks notifications, profile, security, and support only after backend APIs exist. Exit when every displayed operational datum/action is API-backed or clearly unavailable.

### Phase 3 — Harden financial state and authorization

Define pending funds behavior, blocked-case resolution, and reversal policy. Add holds or pending exposure caps, database constraints, pagination, recipient privacy controls, rate limits, and dual control for exceptional decisions. Exit when concurrency and lifecycle tests prove no overspend, duplicate posting, or invalid state transition.

### Phase 4 — Govern and scale AI

Version artifacts and policies, align live/training temporal features, calibrate thresholds, record prediction provenance, measure latency, and bound or asynchronously compute graph results. Exit when every prediction records compatible model/policy versions and monitoring/rollback behavior is documented and tested.

### Phase 5 — Add RAG and explainability responsibly

Add staff-only evidence retrieval/report APIs with source/version provenance, model availability handling, bounded explanations, and explicit human review. Keep RAG non-numeric unless risk policy is formally changed. Exit when investigators can retrieve cited evidence and generate a persisted report through Eagle Vision.

### Phase 6 — Make an explicit deployment-readiness decision

Decide whether the project remains a simulation. Any broader deployment requires environment separation, managed persistence, backups, TLS and security headers, monitoring, incident response, and formal security/model-risk review.

## Validation limitations and non-actions

- The broad API test module did not complete during the assessment; historical test claims were not relied on.
- Local Ollama/RAG was not validated as an operational service and is not in the transfer path.
- No fixes, migrations, seeders, simulation runs, account registrations, transfers, or decisions were executed.
- No model was retrained, replaced, or written.
- Secret values, plaintext credential values, token values, and personal account identifiers are not reproduced in this report.
