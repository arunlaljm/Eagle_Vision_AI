# Eagle Vision AI Investigator Dashboard — Code Audit

**Scope:** Read-only inspection of the current Eagle Vision frontend, FastAPI routes, SQLAlchemy models, transaction services, authorization dependencies, and persisted-data workflow. No application source files were changed.

## Executive summary

The project is not a wholly static prototype: the dashboard shell calls the shared FastAPI backend, staff authentication is checked, transaction lists/details and investigation data are loaded from the database, and an investigator transaction decision is processed by backend code that updates balances, ledger entries, notifications, investigation state, and audit records.

The account-intelligence page is still largely a prototype. Its page-level account data, risk profile, device/IP details, linked entities, and freeze toggle are hardcoded/client-only. Its current loader fetches graph nodes instead of the staff account-list endpoint and disables the freeze button. There are no account-level approve/review/block/unblock API operations. Transaction decisions exist, but their UI controls do not call them. Transaction monitoring performs a single fetch on route load; its “stream” and injected transaction controls are local-only prototype behavior. The dashboard therefore cannot be described as a live event stream or a complete investigator account-management workflow.

## A. Existing architecture

- `backend/app/main.py`: one FastAPI app includes `/api/v1` auth, accounts, transactions, investigations, notifications, admin, simulation, and banking routers. It serves Eagle Vision under `/eagle` and Vice Banks at `/` from separate frontend directories. This is the shared backend/database arrangement requested.
- `frontend/eagle-vision/index.html`: route shell loads each page’s `code.html`, sends bearer-token API requests with `eagleApi`, and dispatches route-specific loaders. Token is stored in `sessionStorage` under `eagle-vision.access-token`.
- `frontend/eagle-vision/*/code.html`: twelve branded page templates (landing, login, executive dashboard, monitoring, AI, graph, account intelligence, investigations, RAG, reports, model health, notifications) plus a popup visual asset/page. The shell provides the principal backend integration; individual templates still contain local prototype scripts/content.
- `backend/app/models/user.py`, `account.py`, `transaction.py`, `prediction.py`, `investigation.py`, `ledger_entry.py`, `audit_log.py`: user/account identity, transfer, model outputs, case workflow, ledger and audit data are persisted separately.
- Transaction flow uses `backend/app/api/transactions.py` and `backend/app/services/transaction_service.py`; assessment is delegated to the AI decision service called from `create_transfer`.

## B. Why customer names are not appearing

Names do exist: `User.display_name` in `backend/app/models/user.py`; accounts link to users through `Account.user_id` and `Account.owner` in `backend/app/models/account.py`. A fallback to `username` is used when display name is empty.

The transaction model already exposes `sender_display_name` and `receiver_display_name` via account-owner relationships (`backend/app/models/transaction.py`), and `TransactionResponse` includes those fields (`backend/app/schemas/transaction.py`). The graph endpoint also maps account numbers to owners and returns `display_name` (`backend/app/api/admin.py`, `get_transaction_network`). So the backend does have identity data in these responses.

The main monitoring loader discards it: `frontend/eagle-vision/index.html`, `loadTransactions()`, renders `tx.sender_account_number` and `tx.receiver_account_number` in the corridor cell rather than the available display-name fields. The detail loader does the same for `insp-corridor`. Thus account numbers appear by explicit frontend choice, not because the transaction endpoint lacks names.

The account dossier has a separate problem: `loadAccounts()` calls `/admin/network`, not `/accounts`; it builds the selector from graph nodes and shows the highest-risk node by default. The page template’s `accData`, selected-account interaction, profile metrics, linked entities, device/IP observations and freeze control (`frontend/eagle-vision/07._account_intelligence/code.html`) are hardcoded. The account detail API returns `owner_username` and `owner_display_name`, but the page does not call it.

**Missing identity fields for a complete account dossier:** a stable customer/user ID in `AccountDetailResponse`, account type (no account-type model field was found), and a backend-provided account risk summary. Existing `created_at` and `status` are already available. Do not add authentication hashes or PIN fields to staff responses.

## C. Database tables and relationships

| Table/model | Relevant fields and relationships | Audit finding |
|---|---|---|
| `users` / `backend/app/models/user.py` | `id`, `username`, `display_name`, `email`, role, active flag, created time; one-to-one `account` | Customer identity exists. Auth hashes and transaction PIN hash are sensitive and must remain excluded from investigator schemas. |
| `accounts` / `backend/app/models/account.py` | `id`, unique `user_id`, `account_number`, UPI, balances/reserved balance/limit, behavior profile, string `status`, synthetic-balance flag, created time, `owner` | Account status exists but is unconstrained string; there is no account type, account action actor/time/reason, or restriction history field. |
| `transactions` / `backend/app/models/transaction.py` | sender user/account, receiver account, reference, amount/type/status/risk/reasons, timestamps/decision actor; relationships to sender and both accounts | Sender/receiver identity can be joined. `sender_user_id` duplicates sender identity represented by sender account and needs invariant enforcement. |
| `predictions` / `backend/app/models/prediction.py` | one-to-one transaction, ML/DL/graph JSON, model versions and decision JSON | Stored model outputs support investigator detail. |
| `investigations` / `backend/app/models/investigation.py` | unique transaction, status, assignee, JSON evidence, notes, outcome, timestamps | Case exists per flagged transaction. No direct account case or customer risk entity. |
| `ledger_entries` / `backend/app/models/ledger_entry.py` | account and transaction posting/reservation entries | Used for transfer postings and reconciliation. |
| `audit_logs` / `backend/app/models/audit_log.py` | actor, action, entity, details and timestamp | Transaction/case actions are recorded; there is no account-action audit because account actions are absent. |

## D. Existing account management features

- `GET /api/v1/accounts/me`, `/me/summary`, `/me/statement`: customer self-service account summary and ledger statement.
- `GET /api/v1/accounts/{account_number}`: authenticated customer can view own account; `ADMIN` and `INVESTIGATOR` can view another account. Response includes account status, balances, behavior profile, creation time and owner username/display name.
- `GET /api/v1/accounts`: returns all account detail records, but is restricted to `ADMIN` only; no search/filter/pagination parameters.
- `GET /api/v1/admin/network`: staff access, computes graph metrics from up to 2,000 recent transactions and returns nodes with account number, display name and graph risk data.
- Eagle account page: selector and profile shell only; no effective persisted account detail, transaction history, suspicious-activity association, account status action, or search/filter workflow.

## E. Missing account management features

1. Staff account list for both `ADMIN` and `INVESTIGATOR`, with server-side name/account/customer ID search, status filters, ordering and pagination.
2. A reliable account detail response with explicit customer ID, account type (if product requires it), status, opened/created date, risk summary, restrictions, and safe customer identity fields.
3. Account-specific transaction-history endpoint (currently staff can fetch a global capped list and filter it in the browser, but there is no account-scoped endpoint or suitable server-side filters).
4. Account-scoped suspicious transaction/investigation listing and risk history.
5. Account action workflow and restriction model, distinct from transaction decisions.
6. Account action reason, confirmation, actor/time, history, reversibility policy, and customer-visible restriction behavior.

## F. Existing account action endpoints and missing endpoints

**No account action endpoints found.** `backend/app/api/accounts.py` has account lookup/list and reconciliation only. Account `status` is a string field; transaction creation checks both account statuses are `ACTIVE` (`backend/app/services/transaction_service.py` and `backend/app/api/transactions.py`). There is no `APPROVED`/`UNDER_REVIEW`/`BLOCKED` account status transition endpoint, no unblock endpoint, no per-action role policy, and no account-action audit trail.

The available `POST /api/v1/transactions/{transaction_id}/decision` is a **transaction** decision, not an account action. It requires `ADMIN` or `INVESTIGATOR`. `APPROVE` completes an under-review transaction if account/balance/limit checks pass; `REJECT` marks it `BLOCKED` and releases its reservation. It closes the related investigation and writes an audit event. It does not change account status.

There are card freeze/unfreeze routes in `backend/app/api/banking.py`, but these operate on a virtual card model and are not account freeze/block operations. Do not wire those routes to account-level buttons.

## G. Transaction history implementation

`GET /api/v1/transactions/me` returns a customer’s own transactions with a capped page size. `GET /api/v1/transactions?limit=&offset=` is staff-only and returns a global list. `GET /api/v1/transactions/{id}/detail` is staff-only and includes the serialized transaction, prediction outputs, and a compact investigation record.

The transaction schema includes reference, amount, transaction type/status, risk level/reasons, sender/receiver account IDs and numbers, sender/receiver display names and UPI IDs, created time and decided time. Detail includes ML, DL, graph and hybrid decision result JSON, model versions, and investigation ID/status/assignee/notes/outcome. Missing/weak points: no currency field in the normal response (the API and UI assume INR); no `decided_by` identity in the response; no explicit investigation reference on the list response; no account-scoped history/filter endpoint; `limit=500` means older records are not visible from the current dashboard without pagination controls.

## H. Simulation and placeholder UI elements

| Element | Location/evidence | Classification | Recommendation |
|---|---|---|---|
| Simulation Lab links in sidebars | Multiple `frontend/eagle-vision/*/code.html` pages point at a legacy `ai-fraud-detection/AiFraudDetection.html?tab=simulation` path; shell link rewriting maps this to `#/ai` | Development/testing-only | Keep only in a clearly labeled, access-controlled testing area; fix route wording/link target if retained. |
| Start/pause/resume/stop controls injected by `loadAi()` | `frontend/eagle-vision/index.html`; calls `/admin/simulation/*`; backend `backend/app/api/simulation.py` | Development/testing-only but operationally real | Keep out of routine investigator workflow or clearly mark “Simulation”; guard production use. It creates simulated customers and processes transfers through the live service, so it can pollute persisted operational data. |
| Stream toggle | `frontend/eagle-vision/04._live_transaction_monitoring/code.html`, `btn-stream-toggle` | Static/local-only control | Remove or replace with a control for a real connection state only after a real event channel exists. It only changes text/icon. |
| Inject transaction | Same page, `btn-inject-tx` | Static placeholder | Remove from production investigator experience. It inserts a fabricated row only in the DOM, with hardcoded IDs, account numbers, amount and scores. |
| Seed rows and initial inspector values | Same page markup | Static placeholder | Clear/replace with loading/empty states; current shell loader overwrites tbody on successful API response, but a loader failure can leave misleading sample rows. |
| Account profile, balances/risk metrics, devices, IPs, linked accounts, freeze button | `frontend/eagle-vision/07._account_intelligence/code.html` | Static placeholder/client-only | Replace from persisted/API-backed data; retain layout and theme. Current shell disables the freeze button after graph lookup, while template’s local script still contains a toggle. |
| Network graph SVG and node data | `frontend/eagle-vision/06._network_graph_analysis/code.html`; shell `loadGraph()` fetches `/admin/network` but only updates a node label and counts | Mixed: real API data plus static visualization | Bind actual nodes/edges to rendered visualization and avoid showing prototype entities as live. |
| Executive dashboard alert cards / chart details | `frontend/eagle-vision/03._executive_dashboard/code.html`; `loadDashboard()` only replaces a subset of KPIs | Static placeholder/mixed | Replace alert rows and chart series with backend aggregates or clearly label as example content. A one-second clock is real local time, not data freshness. |
| Model health values | `frontend/eagle-vision/index.html`, `loadHealth()` explicitly writes “Unavailable”; page also contains prototype metric values | Prototype metrics | Keep model artifact readiness separate from measured precision/recall/latency; do not present uncomputed metrics as live. |
| Case notes/status | `loadInvestigations()` connects note/resolve/escalate actions to APIs; page template has example case card and notes | Mixed | Replace examples after successful load and implement assignment/timeline details in the case UI. |

`backend/app/api/simulation.py` and `backend/app/services/live_simulation.py` run a real background simulation using the customer ecosystem and transfer pipeline. That is a deliberate test utility, not evidence of genuine customer activity. Simulation-origin records are tagged with `sim:<run_id>:` idempotency keys and should be excluded from production monitoring or unmistakably marked.

## I. Live monitoring implementation and limitations

`loadTransactions()` in `frontend/eagle-vision/index.html` requests `/transactions?limit=500` once when the transactions route is rendered. There is no WebSocket or Server-Sent Events implementation in this dashboard path and no polling interval for transactions. `setInterval` occurrences found in the dashboard templates are clocks/landing animation, not transaction ingestion.

New persisted transactions appear after revisiting/reloading the route, not automatically as events arrive. Filtering is client-side across only the fetched 500 rows. The stream button does not pause/resume any connection. The inject button does not persist or call the backend. Status filter options use `APPROVED` and `REVIEW` aliases while persisted transaction statuses are `COMPLETED` and `UNDER_REVIEW`; the loader maps those two statuses but UI label terminology remains inconsistent. Incoming/outgoing direction is not exposed as a filter or explicit field.

## J. Files responsible for key issues

- `frontend/eagle-vision/index.html`: API shell, role check, transaction render, route loaders, account loader, and simulation controls. See `loadTransactions`, `loadTransactionDetail`, `loadAccounts`, `runSimulation`, and `renderRoute`.
- `frontend/eagle-vision/04._live_transaction_monitoring/code.html`: static sample transactions, client-only adjudication, fake stream and inject controls.
- `frontend/eagle-vision/07._account_intelligence/code.html`: hardcoded sample profiles/metrics/device/IP/linked entities and local-only freeze toggle.
- `frontend/eagle-vision/03._executive_dashboard/code.html`: static alert/chart content, despite a subset of live KPI replacement.
- `frontend/eagle-vision/06._network_graph_analysis/code.html`: prototype graph rendering and sample graph entities; loader currently updates summary text, not the SVG graph contents.
- `backend/app/api/accounts.py`: account lookup/list; list role is ADMIN-only and has no query filters or pagination; no account actions.
- `backend/app/schemas/account.py`: response has account data and owner fields but no customer ID, account type or risk summary.
- `backend/app/models/account.py`: status is free-form string; no action/restriction metadata.
- `backend/app/api/transactions.py`: staff global list and detail, transaction decisions, not account actions.
- `backend/app/services/transaction_service.py`: transfer status/balance/ledger and investigator decision behavior.
- `backend/app/api/admin.py`: dashboard aggregates and graph-derived account nodes.
- `backend/app/api/investigations.py`, `backend/app/services/investigation_service.py`: case management and audit timeline.
- `backend/app/api/dependencies.py`, `backend/app/core/security.py`: JWT and role enforcement.

## K. Recommended API changes

1. Add a staff-scoped account search/list endpoint available to `ADMIN` and `INVESTIGATOR`, with server-side pagination, filters, and safe joined owner identity. Define investigator visibility rules explicitly.
2. Add an account detail response containing customer ID, name, account number, account status, created/registration time, account type if modeled, risk summary, and active restrictions. Never serialize password/PIN hashes or bearer tokens.
3. Add account-scoped transaction history and associated investigation/suspicious activity endpoints with pagination and status/direction/time/risk filters. Include currency, decision actor, and investigation reference where needed.
4. Define an account status enum/state machine and authenticated account action endpoints for permitted transitions. Require reason and confirmation data, enforce role policy in the backend, record before/after status, actor, timestamp, and reason in immutable audit history, and define whether pending transactions are rejected/released when an account is restricted.
5. Make account block/restriction checks consistent for sender and receiver and for every transfer entry point, including scheduled transfers and simulation. Specify unblock approval/dual-control policy if required.
6. Add a real event channel (SSE/WebSocket) or bounded polling API with cursor/watermark, reconnect behavior and authorization. Return persisted events only; identify simulation-origin records explicitly.

## L. Recommended frontend changes

1. Render customer name plus account number in monitoring and detail views; retain account number for matching and transfer traceability.
2. Make Account Intelligence use account search/list and `/accounts/{account_number}`; display identity, account metadata, status, risk, restrictions, history and cases from API results.
3. Remove the current client-only freeze toggle and client-only transaction adjudication. Wire transaction actions to `/transactions/{id}/decision`; add separate account actions only after backend endpoints exist. Show confirmation, reason, in-flight state, result and refreshed persisted status.
4. Replace hardcoded rows/alerts/chart samples with empty/loading/error states and real backend aggregates. Do not leave prototype values visible when a request fails.
5. Add server pagination and filters for date/status/risk/direction; use normalized labels for `COMPLETED`/Approved and `UNDER_REVIEW`/Under Review.
6. Render real graph node/edge payload and label the graph scope/time window. Keep sample/simulation tools visibly separated from production monitoring.
7. Preserve the existing black/gold theme, typography, motion and layout identity while making the smallest data-binding and interaction changes.

## M. Security and data integrity concerns

- **Backend role enforcement is present** for staff transaction list/detail/decision, investigations, graph, dashboard and simulation. `get_current_user()` reloads the user and checks `is_active`; `require_roles()` checks current database role, rather than trusting only the role claim.
- **Account list mismatch:** `GET /accounts` is ADMIN-only while the single-account lookup permits investigators. This blocks the investigator’s needed account discovery workflow, not the detail authorization itself.
- **No account-level action authorization/audit exists** because no account action endpoint exists. A frontend-only button cannot enforce or record a restriction.
- **Local token storage:** the Eagle shell stores a bearer token in `sessionStorage`. This reduces persistence after browser close but remains exposed to script injection in the active origin. Avoid unsafe HTML interpolation and consider stronger session/token protections.
- **Unsafe `innerHTML` interpolation:** API-derived reference/status/note/summary values are inserted into HTML strings in `loadTransactions`, `loadInvestigations`, `loadReports`, `loadAccounts`, `loadNotifications`, and SHAP error handling (`frontend/eagle-vision/index.html`). Most values are constrained or internal, but free text such as investigation notes and error text can be attacker-controlled. Build elements and assign `textContent` or sanitize strictly. Avoid injecting stored case notes into attributes/markup.
- **Role/page gate is client-side only for navigation**, but APIs enforce roles. This is acceptable only because backend authorization remains authoritative. It would be clearer to validate profile after session restore and handle 401/403 by clearing token/routing to login.
- **String statuses:** Account and transaction statuses are arbitrary strings at schema/database level; enforce enum/state transitions in service code and constraints/migrations.
- **Simulation writes persisted activity:** only ADMIN can control it, but simulated transactions share tables and monitoring endpoints. Production data needs explicit provenance/filtering.
- **Financial workflow:** transfer code uses transactional balance updates/reservations and ledger postings. It checks active accounts and approval constraints. Test evidence previously observed successful unit coverage for transaction simulation service, ML/DL integration and decision schemas; one broader API test command stalled in an atomic transfer test, so full test-suite status remains unverified in this audit session.
- **Privacy:** account detail response includes balances, behavior profile, and account number for staff. Ensure investigator access is purpose-limited and logged. Avoid returning email unless the workflow needs it. No password/PIN fields appear in the account/transaction response schemas reviewed.

## N. Prioritized implementation roadmap

### P0 — Make investigator actions authoritative and safe

1. Implement account status state machine/endpoints with role checks, reason capture, audit log, reversal policy, and transfer restriction semantics.
2. Wire transaction approval/rejection UI to the existing backend decision endpoint; remove client-only status mutation.
3. Remove the fake inject and fake stream affordances from live monitoring; ensure simulation mode is explicitly labeled and disabled or segregated in production.

### P1 — Make account and transaction identity usable

1. Add staff account search/list with investigator access, name/account search, filters and pagination.
2. Bind account dossier to persisted account detail and display name plus account number, customer ID, status and created date.
3. Add account-scoped transactions/cases/risk views and show sender/receiver names alongside numbers.

### P2 — Deliver reliable monitoring

1. Add API-side transaction filters and pagination; normalize status labels and add direction.
2. Implement SSE/WebSocket or bounded authenticated polling and reconnect/freshness state, backed only by persisted transactions.
3. Bind dashboard alerts/charts/network visualization to actual API payloads and show explicit empty/error/loading states.

### P3 — Harden and validate

1. Replace API-derived `innerHTML` construction with safe DOM text insertion; add explicit response schemas and constrained status values.
2. Add account action audit timeline and investigator access audit coverage.
3. Run complete API/security/integration tests, including account transition authorization, concurrency, ledger balance, customer-visible restrictions, XSS payloads, and simulation-data isolation.

## Verified workflow conclusion

For ordinary customer transfers, `POST /api/v1/transactions` resolves an active recipient and calls `create_transfer`. The service assesses the transaction, persists transaction and prediction, creates an investigation for `UNDER_REVIEW`/`BLOCKED`, records audit and notifications, and commits. Low-risk completed transfers post debits/credits; under-review transfers reserve sender funds; high-risk blocked transfers do not post balances. Investigator approval posts the reserved transfer after rechecking account status/balance/limit; rejection marks it blocked and releases reservation. This establishes a real AI-to-persisted-transaction path in backend code. It does **not** establish real-time delivery to the dashboard, and it does not provide account-level approve/review/block/unblock actions.

## Evidence and limits

This report is based on source inspection and prior safe test observations summarized above. No external service was contacted, no models were retrained, no application files were changed, and no secrets or credentials are included. Runtime behavior may still vary with configuration, database contents, and optional model/RAG dependencies.
