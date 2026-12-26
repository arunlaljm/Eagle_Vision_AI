# Eagle Vision AI and Vice Banks

These are two independent browser applications backed by one FastAPI service
and SQLite database:

- `eagle-vision/` — investigator and administrator workspace.
- `vice_banks/` — customer virtual-banking application.

Both frontends are static HTML route loaders served by the backend. The
backend also serves the `/api/v1/` endpoints; no separate frontend or Node.js
server is needed for normal use.

## Run locally

Set a private `JWT_SECRET_KEY` in `backend\.env` before using authenticated
features. Do not commit `.env` or use the example placeholder in a deployed
system.

Double-click either launcher:

- `eagle-vision\Open Eagle Vision.bat`
- `vice_banks\Open Vice Banks.bat`

Both launchers call `start-backend.ps1`, which checks that the shared backend
serves both apps, starts Uvicorn if needed, waits for readiness, and then opens
the requested app. A startup lock prevents simultaneous launches from starting
competing Uvicorn processes on port 8000. Keep this PC running while using the
apps; do not open their `code.html` files directly.

To run the backend manually from the project root:

```powershell
Set-Location '.\backend'
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Then open `http://127.0.0.1:8000/` for Vice Banks or
`http://127.0.0.1:8000/eagle/` for Eagle Vision AI.

## Docker development

Both frontends are static HTML/CSS/JavaScript served by FastAPI, not Vite or
another Node.js development server. Compose bind-mounts their source folders;
after saving a frontend edit, refresh the browser to fetch the changed files.
The backend source is also bind-mounted and Uvicorn reloads changes under
`backend/app` and `backend/ai_engine`. Docker Desktop file polling is enabled.

Docker development uses the same host database and AI data directories:

- `backend/storage/` persists SQLite, RAG documents, embeddings, extracted
  text, and generated reports.
- Root and backend `saved_models/` directories are mounted read-only.
- `datasets/raw/paysim.csv` is mounted read-only and excluded from the image.
- The existing Windows Hugging Face cache is mounted to reuse the local
  Sentence Transformers model.
- The container uses CPU-only PyTorch and XGBoost builds; it does not install
  CUDA runtimes or require GPU passthrough. Python 3.12 is selected for the
  existing XGBoost 3.4.1 artifact runtime.
- Ollama stays on the Windows host and is reached at
  `host.docker.internal:11434` inside the container.

From the project root in PowerShell:

```powershell
docker compose up -d --build
docker compose ps
docker compose logs -f eagle-vision
docker compose restart eagle-vision
docker compose down
```

The applications are available at `http://localhost:8000/` (Vice Banks),
`http://localhost:8000/eagle/` (Eagle Vision AI), and
`http://localhost:8000/health`. Ordinary source edits do not require a rebuild.
Rebuild after changing `backend/requirements.txt` or the Dockerfile; source
changes are picked up by bind mounts and reload.

## Live fraud-demo checklist

1. From the project root, start the existing Docker service without removing
   persistent storage:

   ```powershell
   docker compose -f docker-compose.demo.yml up -d --build eagle-vision
   docker compose -f docker-compose.demo.yml ps
   Invoke-WebRequest -UseBasicParsing http://localhost:8000/health
   ```

   Do not use `docker compose down -v`. The compose file bind-mounts the
   existing database and model files. Ollama, when used, must be running on the
   host and reachable at `http://localhost:11434`.

2. Open Vice Banks at `http://localhost:8000/` and sign in with an existing
   demo customer account. The local demo credentials file, if provisioned, is
   `backend\storage\simulated_customer_credentials.csv`; keep it private and
   out of source control. Make a normal customer transfer and note its actual
   status.

3. Open Eagle Vision at `http://localhost:8000/eagle/` and sign in with an
   existing investigator/admin account. On Overview, run **Run Normal
   Activity**, then **Run Fan-in Test**, then **Run Layering Test**. The page
   displays each transfer's actual result; failed or skipped transfers are not
   reported as successful.

4. Open **Live Monitoring** or **Network Graph** and choose **All
   demonstration activity** (or **Current demo workflow**) as the source.
   Completed transfers appear as money-flow edges. Blocked and under-review
   attempts are listed separately. Open a transaction's inspection link to
   review its persisted AI assessment.

5. On Overview, use **Test Unusual Amount** (default ₹100,000) after confirming
   the account has at least three prior outgoing transfer attempts and enough
   available balance and daily limit. The transaction detail shows the actual
   median, deviation ratio, available model outputs, and hybrid decision.
   Insufficient history or a transfer-limit failure is shown as such; a large
   amount alone does not guarantee a high-risk decision.

6. In **Investigation Centre**, change the source selector to **All
   demonstration activity** to inspect cases created from demo transfers.
   Show transaction status, risk reasons, amount deviation, and graph
   relationships as produced by the persisted assessment; do not present
   blocked or under-review attempts as completed money movement.

## Master administrator

On a fresh database, configure `MASTER_ADMIN_PASSWORD` privately in the backend
environment and run from `backend`:

```powershell
.\.venv\Scripts\python.exe -m app.services.master_admin_bootstrap
```

New customer/admin passwords must be 12–128 characters and contain at least
one letter, one number, and one special character. Do not put credentials in
frontend files or commit private environment files.

## Application notes

- Both apps use their respective user-supplied PNG logos unchanged.
- Vice Banks uses the local animated city and icon assets.
- Manrope is bundled locally with its SIL Open Font License.
- Interface audio cues are local WAV files and initially muted.
- This is a virtual-banking simulation, not a financial institution or payment
  processor. External payment services are not connected.
