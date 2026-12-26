# Eagle Vision AI / Vice Banks — Technical Assessment

## Scope and confidence

This assessment is read-only. The requested `D:\FinSight AI` directory was not present; the project assessed is `D:\Eagle Vision ai`, which contains the Eagle Vision migration. No application source, database rows, model artifacts, or credentials were changed, and no model was retrained.

Evidence collected includes source-path tracing, schema and migration review, read-only SQLite integrity queries, artifact checks, static syntax/dependency checks, and safe tests. `143` Python files parsed without syntax errors; `pip check`, PaySim sampling tests (3), and real XGBoost/LSTM inference passed. The broad API test module was started against an in-memory database but did not complete its first test after two minutes and was cancelled; its historical “passed” claim was not treated as current proof.

## Actual state

| Area | State | Evidence |
|---|---|---|
| FastAPI/SQLite backend | Implemented for the simulation | Auth, account, transfer, decision, investigation, notification, admin, and simulation routers are mounted in `backend/app/main.py`. |
| Vice Banks customer portal | Partially implemented, with genuine core integration | Login, registration, account, history, and transfer pages call `/api/v1`. Several other pages are static demos. |
| Eagle Vision investigator portal | Not implemented as an application | Thirteen standalone HTML prototypes exist, but none makes an API, WebSocket, or event-stream call; no entry page, package manifest, build, or FastAPI mount exists. |
| XGBoost/LSTM/graph fraud path | Implemented and reached by real stored transactions | `create_transfer()` calls `assess_transaction()`; read-only DB review found 200 predictions for 200 transactions. |
| Hybrid decisions and balances | Implemented for simulation, with policy gaps | Low/complete transfers post balances; high are blocked; incomplete/medium are held for review. Status/risk combinations in the current DB are consistent. |
| RAG and SHAP | Source/artifacts exist but not integrated with the product workflow | No RAG API exists and all persisted decisions have a null RAG result. SHAP has no runtime caller. |
| Production readiness | Not ready | Security, deployment, observability, frontend separation, model governance, and real-time controls are incomplete. |

## Transaction workflow verified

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

This establishes that customer transfers sent through the implemented Vice Banks form do reach the AI path. It does **not** establish that the separate Eagle Vision UI can investigate or decide them, because that UI is disconnected.

## Finding register

| ID | File path | Current implementation | Identified problem | Severity | Recommended solution |
|---|---|---|---|---|---|
| PA-01 | `D:\FinSight AI`; `D:\Eagle Vision ai` | The requested root is absent; the latter is the only matching project. | Tooling and documentation still refer to the old path, making setup and assessment targets ambiguous. | Medium | Select one canonical repository root and update all runbooks and scripts in one change set. |
| PA-02 | `frontend/eagle-vision/`; `backend/app/main.py` | Eagle Vision is a set of 13 HTML visual prototypes. FastAPI mounts only `frontend/vice_banks` at `/`. | The investigator/admin product is neither served nor integrated; it cannot fulfil its stated role. | Critical | Build or restore the Eagle application entrypoint and connect it to authenticated staff APIs before presenting it as operational. |
| PA-03 | `frontend/eagle-vision/**/*.html` | Static client-side interactions alter only the DOM. | Dashboard counts, alerts, cases, model health, RAG chat, reports, account freeze, and decisions shown there are not database-backed. | Critical | Replace fixture/UI-only behavior with API clients and explicit unavailable states until each backend capability exists. |
| PA-04 | `frontend/vice_banks/vice_banks_*` | Auth, account, dashboard, transaction, and transfer screens call the backend. Profile, security, notifications, and support do not. | The customer portal mixes real financial simulation functions with convincing but non-persistent controls. | High | Clearly label unavailable capabilities now; later add narrowly scoped APIs and tests before enabling controls. |
| PA-05 | `backend/app/services/transaction_service.py`; `backend/app/services/transaction_ai_service.py` | Transfers are AI-assessed and prediction records are stored. | The core flow works, but the review policy permits unreserved pending transfers whose aggregate value can exceed the balance. | High | Adopt an explicit funds-hold/reservation model or clearly queue without a payment promise and enforce a pending-exposure limit. |
| PA-06 | `backend/ai_engine/decision_engine/rag_integration.py`; `backend/app/api/` | RAG modules, FAISS artifacts, and a local Ollama adapter exist. | There is no RAG/investigation-report route or transaction call path; current persisted decisions contain no RAG evidence. | High | Introduce authenticated staff-only RAG/report APIs with evidence provenance, health checks, timeouts, and human-review controls. |
| PA-07 | `frontend/README.md`; `DEVELOPMENT_PROGRESS.md`; `frontend/eagle-vision/` | Documentation claims React/TypeScript/Vite applications and completed builds. | There is no `package.json`, lockfile, source application, `dist`, or Node dependency directory for Eagle Vision. Documentation is materially inaccurate. | High | Reconcile claims with the checked-in project; maintain reproducible build manifests and test evidence. |
| PA-08 | project root | No `.git`, container definition, CI workflow, dependency lockfile, or deployment topology was found. | The system is not reproducible or release-governed. | High | Place the project under version control; add locked dependency manifests, CI quality/security checks, and environment-specific deployment configuration. |
| PA-09 | `backend/storage/eagle_vision.db` | Current persisted records are relationally consistent. | SQLite plus local filesystem storage is suitable for a demo, not a concurrent or tamper-resistant banking/fraud system. | High | Keep it explicitly simulation-only; plan managed transactional storage, backups, access control, and immutable/auditable event handling before any broader use. |

## What was intentionally not done

- No fixes, migrations, seeders, simulation runs, account registrations, transfers, or decisions were executed.
- No model was retrained, replaced, or written.
- No secret values, plaintext credential values, token values, or personal account identifiers are reproduced in this report.

See the companion architecture, AI, security, defect, and roadmap reports for the detailed findings.
