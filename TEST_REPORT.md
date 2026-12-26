# Test report

Validation date: 2026-12-23

## Automated checks

| Check | Result |
|---|---|
| Backend `python -m tests.test_backend_api` | PASS — 9 tests, including customer isolation, idempotency/history, completed/pending/blocked decisions, master-admin controls, staff graph, and authorization. |
| Focused transaction, generator, explanation, and model-lifecycle modules | PASS — 53 tests passed for backend API, synthetic simulation, transaction explanations, transaction simulation, model lifecycle, and related service behavior. |
| Model-lifecycle isolated promotion/rollback test | PASS — candidate promotion and rollback preserve and restore the managed model artifact and record audit events. |
| Python source compilation | PASS — `compileall` completed for `app`, `ai_engine`, and `tests`. |
| Eagle Vision `npm.cmd run build` | PASS — TypeScript check and Vite production build. |
| Vice Banks `npm.cmd run build` | PASS — final TypeScript check and Vite production build after the responsive CSS cleanup; bundled asset checks passed. |
| Eagle Vision `npm.cmd audit` | PASS — 0 vulnerabilities reported. |
| Vice Banks `npm.cmd audit` | PASS — 0 vulnerabilities reported. |
| Public asset requests | PASS — local fonts, WAV cues, skyline SVG, and icon SVGs returned HTTP 200 in the preview. |

## Browser checks

- Vice customer registration/login and API-backed dashboard load were exercised against a temporary isolated SQLite database.
- The transfer review flow displayed the backend's `UNDER_REVIEW` status and risk explanation in an earlier browser test; no false approval was shown.
- Latest dashboard layout was checked at a 1365 × 768 viewport; it fits without page-height or horizontal overflow. At 390 px, the overview/settings measure 375 px scroll width against a 375 px content viewport, and the navigation opens, closes, and navigates.
- Final mobile smoke check confirmed 375 px content/scroll width on both overview and settings; the bundled skyline loaded and no static sample identity was shown.
- The chart range control, account/profile links, and local sound preference controls were exercised.
- Eagle staff login, master-admin controls, and graph empty state were tested earlier against an isolated database.
- Eagle Vision and Vice Banks landing pages loaded in a local browser at 375 px width. The measured body/viewport widths were both 375 px, with no horizontal overflow.
- The Eagle Vision landing page and Vice Banks landing page loaded from source files and from the running local server. The running server's Eagle route and Vice Banks route both returned HTTP 200.
- Authenticated investigator dashboard workflows were not exercised with real credentials.

## Latest database and Docker checks

| Check | Result |
|---|---|
| Live database modification | NOT MODIFIED — the existing SQLite database remains at Alembic revision `c8e3f7a912bd`. |
| Live database counts | PASS — read-only verification found 21 accounts and 458 transactions. |
| Isolated migration clone | PASS — an SQLite backup clone upgraded from `c8e3f7a912bd` through workspace head `f4a6c8e0b2d1`; account and transaction counts remained 21 and 458. The clone contained the `simulation_runs` and `model_candidates` tables and `synthetic_label_source` column. |
| Docker Compose configuration | PASS — development and demo Compose files validate. |
| Demo Docker image build | PASS — the current workspace image built successfully. |
| Running demo container health and routes | PASS — the existing container remained healthy and served `/health`, `/`, and `/eagle/` with HTTP 200; it was not restarted and may still use its older image. |
| Live migration deployment | NOT TESTED — migration was intentionally not applied to the mounted database. |
| Container restart with rebuilt image | NOT TESTED — the existing demo container was not replaced or restarted. |
| Ollama and Cloudflare | NOT TESTED — no Ollama inference or public tunnel validation was performed. |

## Latest implementation fixes

- Historical `DEMO_BOOTSTRAP` transactions now record `INCOMPLETE` risk instead of fabricating a LOW risk level after intentionally skipping live AI assessment.
- Synthetic historical bootstrap remains ledger-backed, audited, explicitly sourced, and uses no live AI prediction.
- Explicit synthetic ground-truth labels now have administrator-review provenance in tests and the API.
- Model lifecycle tests now verify temporal dataset preparation, confirmed-label filtering, schema compatibility, promotion gates, and isolated promotion/rollback behavior.
- The implementation plan and eight project documentation files were updated to describe actual behavior and remaining limitations.

## Not fully tested

- This was not an exhaustive automated click-through of every button or viewport.
- RAG behavior, reports, simulation, model-performance screens, WebSockets, and full deployment against production CORS/TLS settings remain unavailable or unverified.
- The full `pytest tests` suite fails during collection because five existing RAG test modules encounter a FAISS-index/metadata mismatch: the loaded index reports 353 vectors while the metadata count does not match. This was not changed or rebuilt.
- Browser tests used a temporary customer/account database and must not be treated as production data.
- Existing model outputs are advisory and not production-calibrated.
