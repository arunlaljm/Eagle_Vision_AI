# Known Limitations

This document distinguishes implemented behavior from checks that still
require a controlled deployment environment.

## Data and banking scope

- Vice Banks is a demonstration frontend; balances and generated accounts are
  synthetic. The software is not a real banking core.
- Synthetic accounts use fictional names and synthetic identifiers. Never
  add real identity documents, credentials, or real customer data to the
  generator.
- Historical bootstrap records have an explicit source and balanced ledger
  effects, but intentionally have no live model inference. Their risk is
  INCOMPLETE, not a prediction.
- A demo scenario does not guarantee a chosen LOW, MEDIUM, or HIGH outcome.
  Actual evidence determines the stored result.

## AI and model lifecycle

- Existing XGBoost and LSTM artifacts are used; the project does not certify
  their generalization, calibration, or suitability for real financial use.
- LSTM sequence analysis is unavailable until the configured prior-history
  requirement is met.
- Graph scores are based on the current heuristic implementation and eligible
  transaction graph, not an independently validated graph learning model.
- Candidate training currently targets XGBoost and explicitly reviewed
  synthetic labels only. It does not continuously train or update models.
- Both classes must be present in each temporal split. Small or poorly
  distributed reviewed datasets can prevent preparation.
- Candidate evaluation and manifest promotion/rollback have not yet been
  exercised end-to-end on an isolated database and artifact registry.
- The candidate training endpoint is synchronous; large jobs may exceed a
  browser/request timeout. A client timeout does not necessarily cancel server
  work.

## Generator

- Runs are persisted and recover as INTERRUPTED after process restart; resume
  is manual. A single active-run slot and per-run/daily transaction limits
  prevent unbounded generation.
- The generator is not a distributed job queue. Multi-worker deployments
  require additional coordination beyond process-local task execution.
- Data cleanup/deletion is not part of the generator workflow; no generated
  account or transaction is silently overwritten or removed.

## Deployment and verification

- A complete `pytest tests` run currently fails during collection in five
  existing RAG test modules because the loaded FAISS index contains 353 vectors
  while its metadata count does not match. The focused transaction,
  generator, explanation, and model-lifecycle tests pass; the unrelated RAG
  artifact mismatch has not been changed.
- The mounted demo database is at an older Alembic revision than the current
  workspace head. It has not been migrated by this implementation. Back up
  and validate the complete migration chain against a clone before updating
  the running deployment.
- The current Docker container may run a previously built image without
  workspace source mounts; successful health checks on that image do not
  establish that the current workspace changes are deployed.
- Docker image rebuild, migrated-container startup, restart persistence on the
  new image, authenticated dashboard visual review, and Ollama/tunnel behavior
  must be marked NOT TESTED unless explicitly rerun after a safe deployment
  update.
- Security, privacy, regulatory, disaster recovery, and production
  availability require independent review.
