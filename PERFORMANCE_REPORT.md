# Eagle Vision AI Performance Report

## Scope and measurement method

Audit snapshot: 2026-12-22. Local measurements were taken against the already
running Docker Compose application at `http://localhost:8000`. Browser timings
are one observed navigation per landing page, not a statistically significant
benchmark. No public tunnel, authenticated customer workflow, transaction, or
AI inference was triggered during baseline collection.

The SQLite database was opened read-only for aggregate row counts and
`EXPLAIN QUERY PLAN`. No row contents, credentials, or environment values were
read into the report.

## Before optimization

| Measurement | Vice Banks | Eagle Vision AI |
|---|---:|---:|
| Local origin TTFB (curl, one sample) | 38.6 ms | 8.0 ms |
| Browser navigation TTFB | 14.2 ms | 12.1 ms |
| First Contentful Paint | 908 ms | 792 ms |
| DOMContentLoaded | 903.9 ms | 781.7 ms |
| Load event | 1,429.6 ms | 781.8 ms |
| Entry HTML transferred | 39,820 B | 117,688 B |
| Total browser resource transfer | 13,175,064 B | 7,821,509 B |

These are local browser observations; Cloudflare/public-network timings were
not available because no tunnel URL was active during the baseline.

Additional observations:

- The frontend is 129.68 MiB: 70 PNG files account for 126.34 MiB. SHA-256
  identified 11 duplicate-content groups with 48 redundant copies.
- The Vice Banks landing route downloads a 1,123,091-byte HTML document, three
  PNGs of about 2.5–3.1 MB each, a second copy of one identical 3.1 MB image
  under another URL, and a 573 KB audio file.
- The Eagle Vision landing route transfers about 7.8 MB, including a 2.1 MB
  hidden-dialog image and several 1.2–1.9 MB hero images.
- Both landing documents load Tailwind from its runtime CDN. The browser
  reports Tailwind's production warning. Google Fonts are separate external
  requests. There is no `package.json`, frontend bundler, or production build
  configuration; there is no existing JavaScript bundle to tree-shake.
- No HTTP compression middleware is configured. The frontend route loaders
  explicitly use `cache: 'no-store'`.
- Docker Compose is in development mode (`uvicorn --reload`) with source and
  frontend bind mounts. Docker reports 167.6 MiB container memory and a 2.87%
  CPU snapshot; this is one idle-ish sample, not a peak.
- The running Docker image is 3,743,148,608 bytes. Its recorded image layers
  include a 2.16 GB Python dependency-install layer, a 323 MB OS/build-tool
  layer, 137 MB of frontend files, and 35.7 MB of root saved models.
- Container Torch is `2.16.0+cpu`; it has no CUDA build and reports CUDA
  unavailable. The Dockerized AI path is CPU-only despite the host RTX 4060.
- Read-only DB counts: 204 transactions, 13 accounts, 14 users, and 155
  investigations. Transaction indexes exist for individual IDs/status/date
  fields, but not for the sender-history or graph-history filter/order
  combinations. SQLite's graph-history plan uses the status index and a
  temporary sort; the sender-history plan scans the created-at index.
- The transfer path fetches every matching daily amount into Python to sum it.
  It reads up to 1,000 graph transactions and rebuilds graph analysis for each
  assessment. The ML/DL integration is already process-cached after its first
  use. In contrast, the RAG endpoint constructs a new pipeline, embedding
  model, FAISS index, and BM25 index for every question.
- The Docker image tag queried was not present under the expected tag, so an
  image-size measurement was unavailable. The running container's memory and
  CPU were measurable.

## Changes and after measurements

### Implemented changes

- Added GZip response compression for responses of at least 1 KB. `/api/*`
  responses use `Cache-Control: private, no-store`; no private API data is
  publicly cached.
- Replaced Python-side daily transfer summing with SQL `SUM`, eager-loaded
  sender/receiver relationships for history reads, and added two composite
  indexes through an additive Alembic migration.
- Cached the RAG pipeline per process and limited concurrent RAG work.
  Fraud-model initialization is synchronized; concurrent assessments are
  bounded and capacity exhaustion remains an incomplete, human-review outcome.
- Added a demo Compose mode with no source-code bind mounts or reload, one
  Uvicorn worker, health checks, and existing persistent data/model mounts.
  Development Compose retains hot reload. The optimized demo image was built
  once; normal launcher startup does not force a rebuild.
- Added preconnect hints and low-priority asynchronous decoding hints only.
  No image, logo, font, color, layout, or animation was replaced or redesigned.
  Before/after landing-page screenshots were visually reviewed and appeared
  unchanged.

### After measurements

| Measurement | Vice Banks | Eagle Vision AI |
|---|---:|---:|
| Local origin TTFB, 12 curl samples (median / p95) | 7.4 / 9.8 ms | 8.2 / 8.7 ms |
| Browser TTFB, one cache-disabled sample | 15 ms | 15 ms |
| Browser FCP, one cache-disabled sample | 344 ms | 208 ms |
| Browser DOMContentLoaded / load | 314 / 836 ms | 179 / 180 ms |
| Browser total transfer, one cache-disabled sample | 9,227,624 B | 7,833,282 B |

The browser figures are single observations, not a controlled benchmark:
baseline browser cache conditions were not recorded, and the Vice Banks
baseline entry route differs from the direct landing HTML route measured after.
Treat them as current local observations, not guaranteed improvements. The
public Cloudflare route was not started for this measurement.

GZip transfer sizes were measured directly against identity responses:

| HTML route | Identity | GZip | Reduction |
|---|---:|---:|---:|
| Vice Banks entry `/` | 39,765 B | 8,942 B | 77.5% |
| Eagle entry `/eagle/` | 117,635 B | 24,748 B | 79.0% |
| Vice Banks landing HTML | 1,122,791 B | 826,499 B | 26.4% |
| Eagle landing HTML | 19,423 B | 5,439 B | 72.0% |

Repeated local `/health` TTFB was 3.9 ms median and 6.1 ms p95 over 12
requests. The authenticated admin endpoint returned 401 without credentials
and included `Cache-Control: private, no-store`.

The same 204-transaction database was backed up to temporary benchmark copies.
The “before” copy had only the two new indexes removed; the live database was
not altered by the benchmark. Each query timing is the median of 500 local
SQLite executions:

| Query | Before | After | Observed plan change |
|---|---:|---:|---|
| Sender transaction history | 0.0262 ms | 0.0083 ms | Created-at index scan to composite sender/source/type index |
| Graph transaction history | 0.0145 ms | 0.0080 ms | Status scan plus temporary sort to composite index without temp sort |
| Daily transfer sum | 0.0126 ms | 0.0084 ms | Status-only lookup to composite source/type/status/date lookup |

These are small-dataset local timings and should not be extrapolated as
production-scale latency.

A synthetic, non-persisted fraud assessment with 15 sender-history records and
200 graph-history records ran on the CPU-only Docker image. The first run,
including model initialization, took 2.6115 s; three warm runs had a 0.1267 s
median. ML, DL, and graph signals were all `READY` in these runs. This is not a
live customer transaction or a GPU benchmark.

The development container measured 429.1 MiB memory and 3.05% CPU in one
post-validation snapshot. The baseline snapshot was 167.6 MiB and 2.87%;
these are not controlled or peak-load measurements, so resource limits were
not inferred from them.

The database still contains 14 users, 13 accounts, 204 transactions, and 155
investigations (1,323,008 bytes). The only live-database change was adding
indexes; stored transaction rows were not reset. Existing storage, RAG,
models, PaySim, and environment configuration remain mounted/preserved.

### Validation and remaining limits

- Backend API suite: 24 tests passed in 9.851 s, including registration/login,
  transfer, idempotency, fraud-review, compression, and private-cache checks.
- Both development and demo Compose files validate; the demo image built
  successfully. Demo-mode runtime startup was not exercised, to avoid
  interrupting the already-running development service.
- `cloudflared` is installed, but no tunnel was active. Public latency and
  public login/transaction flows were not tested; no demo tunnel was exposed
  during this audit. Authenticated browser workflows were also not tested with
  real credentials.
- No frontend build system or `package.json` exists, so bundling, tree shaking,
  and route code splitting could not be applied safely. The Tailwind CDN
  warning remains. The frontend is still 129.68 MiB, mostly large PNGs; assets
  were not recompressed or deduplicated because the strict visual-quality
  requirement takes priority. No immutable public cache headers were added
  because the asset URLs are not content-versioned.
- The Docker image remains about 3.74 GB and contains CPU-only PyTorch; CUDA is
  unavailable inside the container. The host RTX 4060 is therefore not used
  by this Docker inference path.
