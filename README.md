# Eagle Vision AI

Eagle Vision AI is a local development project for investigating suspicious
activity in a **simulated banking environment**. It combines two browser
applications, one Python API, a SQLite database, and existing fraud-analysis
models. It does not connect to real banks, payment networks, or move real
money.

This guide is the starting point for a developer new to the repository. It
covers the system layout, a Windows setup, how to run it, and where to find
the detailed technical documentation.

## Start here

1. Follow [Local setup](#local-setup-windows) to install the backend.
2. Start one of the frontends using its launcher, or run the API manually.
3. Read [How the project fits together](#how-the-project-fits-together)
   before changing an API, a UI workflow, or a model.
4. Check [Documentation map](#documentation-map) and
   [Known setup and testing notes](#known-setup-and-testing-notes) before
   relying on old reports or test results.

## Applications

| Application | Who uses it | Local URL |
|---|---|---|
| Vice Banks | Customer-facing virtual banking demo | <http://127.0.0.1:8000/> |
| Eagle Vision AI | Investigator and administrator workspace | <http://127.0.0.1:8000/eagle/> |
| FastAPI / OpenAPI | Backend API and interactive API documentation | <http://127.0.0.1:8000/docs> |
| Health check | Backend readiness | <http://127.0.0.1:8000/health> |

Both browser applications are static HTML, CSS, and JavaScript served by the
same FastAPI process. They share the backend API and database; a separate
Node.js frontend server is not required for normal use.

## How the project fits together

```text
Vice Banks customer app ─┐
                         ├── FastAPI (/api/v1) ── SQLAlchemy ── SQLite
Eagle Vision staff app ──┘          │
                                    └── saved ML / graph analysis components
```

A customer can register and use the simulated account and transfer workflows.
Transfers go through the backend's assessment and persistence flow; depending
on the available signals and decision, a transfer may complete, be held for
review, or be blocked. Investigators and administrators use staff-protected
API operations. Model outputs are advisory and are not production-calibrated.

Useful areas of the repository:

| Path | Purpose |
|---|---|
| `backend/app/` | FastAPI routes, configuration, persistence, authentication, and services |
| `backend/ai_engine/` | ML, LSTM, graph, hybrid decision, and RAG components |
| `backend/alembic/` | Database migration configuration and revisions |
| `backend/tests/` | Backend tests |
| `backend/saved_models/`, `saved_models/` | Existing trained model artifacts; preserve these |
| `backend/storage/` | Local database and runtime storage |
| `frontend/vice_banks/` | Customer application and its Windows launcher |
| `frontend/eagle-vision/` | Investigator application and its Windows launcher |
| `docs/` | Architecture, workflows, implementation notes, and user-facing guides |
| `datasets/` | Local datasets used by selected development/demo workflows |
| `launcher/` | Optional Windows desktop launchers |

## Local setup (Windows)

### Prerequisites

- Windows 10/11 and PowerShell.
- Python 3.12 and the Python launcher (`py`).
- Git, if you are cloning the repository.

The backend requirements include scientific and AI/ML packages, so the first
dependency installation can take several minutes and use substantial disk
space. There is no checked-in Python lockfile; package versions are resolved
from `backend/requirements.txt` during installation.

### 1. Create the Python environment

Run these commands from the repository root:

```powershell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python.exe -m pip install --upgrade pip
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

If `py -3.12` is not available, install Python 3.12 and retry. Do not install
project dependencies into the system Python.

### 2. Configure the backend

Create a private local environment file:

```powershell
Copy-Item backend\.env.example backend\.env
```

Generate a private JWT key:

```powershell
backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

Copy the generated value into `JWT_SECRET_KEY` in `backend\.env`. Keep this
file private; do not commit or share it. The example file is for local setup
only, not a production secret.

The development defaults use a SQLite database at
`backend/storage/eagle_vision.db` and enable automatic creation of missing
tables. Do not point a new setup at another developer's database or overwrite
existing database/model files.

### 3. Start the application

**Option A — use a frontend launcher:** double-click either
`frontend\vice_banks\Open Vice Banks.bat` or
`frontend\eagle-vision\Open Eagle Vision.bat`. The launcher starts the shared
backend if it is not already running, then opens the selected application.
Keep the computer running while using the app.

**Option B — start the backend yourself:** from the repository root, run:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Then open the desired URL from the [Applications](#applications) table.
Press `Ctrl+C` in the terminal to stop the server.

The first launch may take longer while the backend loads its saved models.
Register a customer through Vice Banks to try the customer workflow. This
README does not provide shared/default login credentials. Staff accounts and
the master administrator require private provisioning; see
[backend/README.md](backend/README.md).

## Optional: Docker

Docker Desktop and Docker Compose can run the shared API and both frontends
in a container. From the repository root, first create `backend\.env` and set
a private `JWT_SECRET_KEY` as described above. Then run:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f eagle-vision
```

The services are available at `http://localhost:8000/` and
`http://localhost:8000/eagle/`. Stop the service with `Ctrl+C` to leave the
log view, then run `docker compose down` when you want to stop the container.
Do not add `-v`: the project uses persistent host directories for database
and model/runtime data.

The Compose setup expects the repository's model directories and
`datasets/raw/paysim.csv` to be present. Ollama is optional and is only needed
for workflows that use the local RAG/LLM integration. The first image build
downloads large Python/AI dependencies.

## Development workflow

- **Backend API:** run from `backend/`; interactive API documentation is at
  `/docs`.
- **Frontend:** edit the static files under the relevant frontend directory
  and refresh the browser. Do not open nested `code.html` files directly;
  use the application route served by FastAPI.
- **Configuration:** update your untracked `backend/.env`, not
  `backend/.env.example` with local secrets.
- **Database:** use a separate local or temporary database for experiments.
  For non-development schema changes, use Alembic migrations rather than
  relying on automatic table creation.
- **Models and datasets:** do not retrain models or replace saved artifacts
  as part of ordinary app startup or testing. Follow the model-evaluation
  guidance before changing them.

To run a focused backend test from the repository root:

```powershell
Set-Location backend
.\.venv\Scripts\python.exe -m tests.test_backend_api
```

See [backend/README.md](backend/README.md) for API details, account
provisioning, transaction behavior, and additional test commands.

## Documentation map

| Read this | For |
|---|---|
| [docs/PROJECT_ARCHITECTURE.md](docs/PROJECT_ARCHITECTURE.md) | System components and boundaries |
| [docs/TRANSACTION_LIFECYCLE.md](docs/TRANSACTION_LIFECYCLE.md) | Transfer states and lifecycle |
| [docs/DATABASE_AND_API_FLOW.md](docs/DATABASE_AND_API_FLOW.md) | Database and request flow |
| [docs/AI_FRAUD_DETECTION_EXPLAINED.md](docs/AI_FRAUD_DETECTION_EXPLAINED.md) | Fraud-analysis concepts and interpretation |
| [docs/MODEL_TRAINING_AND_EVALUATION.md](docs/MODEL_TRAINING_AND_EVALUATION.md) | Model artifacts, training, and evaluation |
| [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | Current limitations |
| [docs/DEMO_PRESENTATION_GUIDE.md](docs/DEMO_PRESENTATION_GUIDE.md) | Demonstration walkthrough |
| [backend/README.md](backend/README.md) | Backend setup, routes, and provisioning |
| [TEST_REPORT.md](TEST_REPORT.md) | Recorded validation and test limitations |
| [DEVELOPMENT_PROGRESS.md](DEVELOPMENT_PROGRESS.md) | Project-level development status |

Some root-level assessment and audit reports are point-in-time snapshots and
may overlap or become outdated as implementation changes. Check their date
and compare claims with the current code and the test report before treating
them as current behavior.

## Known setup and testing notes

- The local SQLite database is development/demo data. Do not treat it as a
  production banking system or connect real customer/payment data.
- Some demo/scenario features require the local PaySim dataset. Basic customer
  registration does not depend on that dataset.
- Optional RAG features depend on local Ollama/model availability.
- The latest checked-in test report records that full pytest collection was
  blocked by an existing FAISS index/metadata count mismatch. Review
  [TEST_REPORT.md](TEST_REPORT.md) for the reported results and scope before
  interpreting a test run.
- Python dependencies are not pinned in a lockfile, so a fresh installation
  can resolve newer package versions than the original development setup.

## Safety

This project is a virtual-banking and fraud-investigation demo. It is not a
bank, payment processor, or production fraud-control service. Do not use it
to hold real money, make real financial decisions, or store real customer
credentials or financial data.
