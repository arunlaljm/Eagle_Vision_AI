# Eagle Vision AI implementation plan

## Objective

Complete and validate the existing Eagle Vision AI and Vice Banks applications
without rebuilding them, replacing trained models without evidence, or
resetting the shared database.

## Existing architecture found

- One FastAPI application serves both static frontends and `/api/v1`.
- SQLAlchemy and Alembic persist users, accounts, transactions, ledger entries,
  AI predictions, investigations, audit logs, notifications, and live events.
- Vice Banks and Eagle Vision are separate static HTML applications that share
  that API and database.
- Transfer creation, staff decisions, saved XGBoost/LSTM inference, graph
  analysis, behavioural features, and hybrid decisions already have backend
  implementations.
- An admin-only synthetic generator and separate audited historical bootstrap
  are present. Generator runs now persist checkpoints and recover after a
  restart as interrupted runs for explicit manual resume.
- Root Docker Compose is a development service; a separate demo Compose file
  runs one worker and shares persistent host directories.
- No Git repository is present at the project root; existing files must be
  preserved carefully and no Git-based rollback is available.
- Both Compose manifests validate and Docker Desktop is available. The demo
  container is currently healthy and serves both applications.
- The mounted database was read at Alembic revision `c8e3f7a912bd`; the
  workspace migration head is now `f4a6c8e0b2d1`. The live database has not
  been changed.
- The investigator UI currently rounds XGBoost probability display to three
  decimal places and has no simple-versus-technical decision explanation.
- Historical bootstrap previously recorded a LOW score despite intentionally
  skipping inference. It now records INCOMPLETE so the absence of an
  assessment is not mistaken for a model result.
- Staff now have evidence-based simple and technical transaction explanations.
- The synthetic workflow has dry-run preview and manually reviewed label
  provenance. A separate XGBoost candidate lifecycle supports temporal
  datasets, evaluation, explicit promotion, and rollback. Promotion and
  rollback success paths are covered using an isolated database and artifact
  directory; full model training and failure-recovery paths remain untested.

## Phases

1. **Audit and baseline** — trace the transfer lifecycle, authentication,
   inference, graph eligibility, migrations, routes, UI loading, launchers,
   Docker mounts, and existing tests. Record current behavior and known gaps.
   Baseline Compose validation and HTTP health checks pass; visual checks have
   started.
2. **Transaction correctness and explainability** — address only verified
   correctness or integration defects; expose stored evidence in investigator
   explanations without altering risk decisions or leaking internal evidence
   into customer views.
3. **Generator and controlled model lifecycle** — keep inference separate from
   training; persist bounded generation-job state and idempotency; only
   prepare supervised data from explicitly labeled records. Keep candidate
   artifacts separate from deployed models, evaluate on temporal train,
   validation, and test splits, and require explicit promotion with rollback.
   Focused dataset and promotion-gate tests pass; artifact promotion,
   rollback, and a full model training run remain to be validated in isolation.
4. **UI consistency** — preserve both existing designs and routes; check the
   rendered views, responsive layout, polling/error states, and actions against
   actual API data. Fix only demonstrated overlap, stale-state, or workflow
   inconsistencies.
5. **Docker/deployment** — preserve the existing single-backend/single-database
   topology; validate Compose configuration, image build, health, routes, and
   persistence using the existing data mounts. Back up and test the pending
   Alembic migration before updating the running demo container. Never run
   volume-removing commands or overwrite the mounted database/model files.
6. **Documentation and acceptance report** — the requested architecture,
   transaction lifecycle, AI explanation, database/API, training, demo,
   viva, and limitation documents now describe the observed implementation.
   Report executed tests and environment-dependent checks as PASS, FAIL, or
   NOT TESTED.

## Safety and validation constraints

- Do not reset, delete, or migrate the configured shared database during
  development validation. Test migrations on an isolated temporary database.
- Do not claim inference, model improvement, Docker startup, or visual
  validation unless the corresponding check is run.
- Use focused tests first, then relevant integration/build checks.
- Keep missing AI signals unavailable and preserve the existing safe review
  policy.
- Treat synthetic scenarios as provenance, not ground truth. No automatic
  retraining or promotion.
- Historical bootstrap transactions have no prediction; they are marked
  INCOMPLETE, remain explicitly synthetic, and have balanced ledger postings.

## Validation results

- **PASS** — focused backend API, simulation, transaction explanation,
  transaction simulation, and model lifecycle modules: 53 tests passed.
- **PASS** — Python `compileall`.
- **PASS** — both Docker Compose configurations validate; the current demo
  Docker image builds.
- **PASS** — migration chain was applied to an isolated clone from
  `c8e3f7a912bd` through `f4a6c8e0b2d1`; clone account and transaction counts
  remained 21 and 458. The mounted database remains at `c8e3f7a912bd` with
  those same counts.
- **PASS** — existing running container health endpoint and both frontend
  routes returned HTTP 200. This container still uses its prior image.
- **PASS** — source frontend landing pages loaded in a local browser at
  375-pixel width without horizontal overflow. This did not exercise backend
  integration or authenticated dashboard workflows.
- **FAIL** — full `pytest tests` collection is blocked by five RAG test
  modules whose FAISS index vector count is 353 and does not match metadata.
  No unrelated RAG artifact was changed.
- **NOT TESTED** — restart the demo container on the new image, migrate the
  mounted database, authenticated investigator UI, real-model candidate
  training, Ollama connectivity, Cloudflare Tunnel, and external browser
  acceptance.
- Use the root Compose service for development and the demo Compose service
  for deployment-style checks; retain their existing persistent mounts.

## Completion tracking

This plan is a phased work order, not a claim that the requested platform is
already complete. Each phase will be updated in the final factual report with
PASS, FAIL, or NOT TESTED results.
