# Project inspection

Inspection date: 2026-12-18

## Existing architecture

The repository already contains a Python/FastAPI backend in `backend/`, research/data/model directories, and a frontend workspace. The backend uses SQLAlchemy with SQLite by default, Pydantic request/response models, JWT bearer authentication, and Argon2 password hashing. Existing ML/AI components include XGBoost, a PyTorch LSTM, NetworkX graph analysis, Sentence Transformers/FAISS, and an Ollama-backed RAG pipeline. Existing model artifacts and AI modules were preserved.

Two independent frontends now live under `frontend/`:

- `frontend/eagle-vision/`: React 18 + TypeScript + Vite staff application.
- `frontend/vice-banks/`: React 18 + TypeScript + Vite customer application.

The apps use separate API clients and token keys, but share the existing FastAPI API and database. Vite's local development proxy points `/api` to port 8000. No second backend was added.

## User-provided brand assets

| Brand | Runtime asset | Inspection |
|---|---|---|
| Eagle Vision | `frontend/eagle-vision/public/assets/branding/eagle-vision-logo.png` | 800 × 768 RGBA PNG with alpha; preserved without edits. |
| Vice Banks | `frontend/vice-banks/public/assets/branding/vice-banks-logo.png` | 768 × 768 RGBA PNG with alpha; preserved without edits. The user-selected source includes a watermark, which remains intact. |

The Vice Banks project also contains `frontend/vice-banks/vice-banks-asset-pack/`. Its animated `assets/img/skyline.svg` and 22 line icons are bundled and used by the app. Screenshot crops containing a fixed sample identity are retained only in the source pack and are not used as live customer data or branding.

## Database and authentication

The default SQLite database is `backend/storage/eagle_vision.db`. Its Alembic revision is `a6d32f4180b1`; the database contains the `admin#1` master-admin account. The bootstrap stores the password as an Argon2 hash. No plaintext credential file was created. Passwords must contain a letter, a number, and a special character; customer/admin creation also enforces a 12–128 character length.

## Constraints found during inspection

- The backend is a virtual-banking simulation; it does not connect to real banking rails or move real money.
- The backend does not expose a WebSocket endpoint; Eagle Vision refreshes its API-backed data on a 15-second interval.
- RAG, report generation, simulation, and model-performance UI pages are marked unavailable where the corresponding APIs are absent.
- The Vice Banks asset-pack reference crops include sample content such as “Alex Carter”; those static identities are not surfaced in the live dashboard.
- The supplied asset pack has no license/attribution file. Its use is recorded as user-provided; commercial rights were not independently verified.

See [DEVELOPMENT_PROGRESS.md](./DEVELOPMENT_PROGRESS.md) for implemented scope and remaining work.
