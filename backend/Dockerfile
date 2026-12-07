# SafeVision AI API image (Python 3.11 as specified in the blueprint).
FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# WeasyPrint (PDF reports) needs Pango and a font with good Unicode coverage.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

# Install dependencies first so Docker caches this layer between code changes.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
# Sample video for the seeded demo camera.
COPY demo ./demo

# Run as an unprivileged user.
RUN useradd --create-home --uid 1000 safevision \
    && mkdir -p /data/storage && chown safevision /data/storage
USER safevision

EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=5 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/v1/health').status==200 else 1)"

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
