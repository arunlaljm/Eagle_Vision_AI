
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

WORKDIR /app/backend

# System libraries required by AI/ML packages
RUN sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources && \
    apt-get -o Acquire::Retries=3 update && \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
    libgomp1 \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Install Python dependencies
COPY backend/requirements.txt ./requirements.txt
RUN sed -E 's/\r$//; /^(torch|xgboost)$/d' requirements.txt > /tmp/requirements-docker.txt && \
    pip install --upgrade pip && \
    pip install --index-url https://download.pytorch.org/whl/cpu \
        "torch==2.16.0+cpu" && \
    pip install "xgboost-cpu==3.4.1" && \
    pip install -r /tmp/requirements-docker.txt

# Copy backend application
COPY backend/ ./

# Copy both frontend applications
COPY frontend/ /app/frontend/

# Copy root-level trained models
COPY saved_models/ /app/saved_models/

# Runtime data is supplied through persistent bind mounts.
RUN mkdir -p /app/backend/storage /app/backend/reports /app/datasets/raw /app/reports

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
