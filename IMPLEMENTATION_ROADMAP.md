# Implementation Roadmap

## Preconditions

This is a recommended plan only. No implementation was started as part of the assessment. Keep the system labelled simulation-only until phases 0–3 are accepted and verified.

## Phase 0 — Contain critical local risk

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| `backend/storage/simulated_customer_credentials.csv`; `backend/storage/eagle_vision.db`; model artifact paths | Plaintext demo passwords and writable DB/model/RAG files are accessible to ordinary authenticated OS users. | Credential disclosure, ledger tampering, and malicious model deserialization are possible. | Critical | Restrict ACLs/service identity, remove/rotate plaintext credentials, and introduce artifact integrity verification before any feature work. |

Exit gate: a non-privileged local account cannot read/modify service data or artifacts; no plaintext password store remains; model/index manifests are verified at startup.

## Phase 1 — Establish a reproducible baseline

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| project root; `frontend/README.md`; `DEVELOPMENT_PROGRESS.md`; `requirements.txt` | No source-control metadata, lockfiles, container/deployment specification, or Eagle frontend build files are present. | The released system cannot be reproduced or reliably audited. | High | Establish canonical root/repository, pin dependencies, add CI, correct docs, preserve non-destructive test evidence, and separate training commands from tests. |

Exit gate: a clean machine can build both frontends and backend from declared manifests; CI performs lint, syntax, migration, dependency, and safe integration checks without rewriting artifacts.

## Phase 2 — Make the two applications real and separate

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| `frontend/eagle-vision/`; `backend/app/main.py`; Vice Banks static screens | Vice Banks partly uses APIs; Eagle Vision is unserved/disconnected; several Vice screens are fake. | The required two-frontend architecture is only visual. | Critical | Create/restore independent frontend entrypoints, separate branding/routing/auth guards, shared typed API contracts, and server-backed unavailable states. |

Sequence: first staff authentication and case list; then transaction detail/decision/timeline; then customer notifications/profile/security/support. Do not expose a button as operational until its persistence/API test exists.

Exit gate: customer and investigator applications run separately, share the backend/database, and every visible operational figure/action is demonstrably sourced from the API.

## Phase 3 — Harden transfer state and authorization

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| `transaction_service.py`; transaction/account models; auth/accounts APIs | Review transfers are not reserved; blocked cases have no resolution; list/recipient endpoints are broad. | Payment commitments, privacy, and staff decision controls are incomplete. | High | Define a state machine and hold ledger, add database constraints, recipient privacy controls, pagination, rate limits, MFA/abuse protections, and case-resolution/dual-control policy. |

Exit gate: concurrency and lifecycle tests prove no overspend, no duplicate post, no invalid transition, intentional blocked-case handling, and correct balance reconciliation.

## Phase 4 — Govern and scale the AI path

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| `transaction_ai_service.py`; `ml_dl_integration.py`; graph modules; split artifact directories | Stored inference works but uses unversioned artifacts, hard-coded thresholds, per-sender step values, synchronous graph work, and no model governance. | Scores are not calibrated/reproducible enough for stronger operational claims. | High | Version artifact manifests, align live/train features and temporal semantics, calibrate/approve thresholds, create model cards/monitoring, and bound/move graph work off the request path. |

Exit gate: every prediction records a model/policy/corpus version, model quality and latency criteria are documented, and drift/rollback procedures are tested.

## Phase 5 — Integrate RAG and explainability responsibly

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| `rag/`; `rag_integration.py`; `ml/explain.py`; missing routes | RAG/SHAP code exists but has no user workflow; local LLM availability is not operationally managed. | Investigation intelligence and explanation claims are unimplemented. | High | Add staff-only evidence retrieval/report APIs, source/version provenance, LLM timeout/health controls, human approval, and bounded explanations. Keep RAG non-numeric unless policy explicitly changes. |

Exit gate: an investigator can retrieve cited evidence and generate a persisted report through the staff application, with unavailable-model behavior tested and no unsupported claims shown.

## Phase 6 — Production readiness decision

| Finding drivers / paths | Current implementation | Problem | Severity | Recommended solution |
|---|---|---|---|---|
| `main.py`; SQLite/local storage; no deployment configuration | Development configuration auto-creates schema and stores state locally. | The project is a simulation backend, not a deployable financial service. | High | Decide whether the product remains a demo. If broader deployment is approved, introduce environment separation, managed persistence, backups, TLS/security headers, monitoring, incident response, and formal threat/model-risk review. |

Exit gate: an explicit architecture/security/model-risk approval has been obtained. Do not infer production readiness from the current successful inference and database checks.
