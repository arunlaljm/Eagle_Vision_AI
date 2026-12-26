from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEMO_COMPOSE_FILE = PROJECT_ROOT / "docker-compose.demo.yml"
ENV_FILE = PROJECT_ROOT / "backend" / ".env"

COMPOSE_SERVICE = "eagle-vision"
DATABASE_PATH_IN_CONTAINER = "/app/backend/storage/eagle_vision.db"
HEALTH_URL = "http://localhost:8000/health"
FRONTEND_URL = "http://localhost:8000/eagle"
EAGLE_DASHBOARD_URL = "http://localhost:8000/eagle"
OLLAMA_URL = "http://localhost:11434/api/tags"

DOCKER_ENGINE_TIMEOUT_SECONDS = 180
BACKEND_HEALTH_TIMEOUT_SECONDS = 600
POLL_INTERVAL_SECONDS = 5
