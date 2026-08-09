# Self-contained build: this repo now vendors the frozen VISTA domain
# packages it needs at runtime under vendor/vista_domain/ (see
# DEPLOYMENT.md), so the build context is just this repo -- no sibling
# checkout required. Works unmodified on Render/Railway/Fly.io/any
# Docker-runtime host pointed at this repo's root.
#
#   docker build -t vista-api .
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    VISTA_DESKTOP_PATH=/app/vendor/vista_domain \
    PYTHONPATH=/app/vendor/vista_domain

WORKDIR /app

COPY . /app/

RUN find /app -type d \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".ruff_cache" -o -name ".git" \) -prune -exec rm -rf {} + \
    && pip install --no-cache-dir -r requirements.txt

EXPOSE 8000

# $PORT is injected by most PaaS hosts; 8000 is the local-run fallback.
CMD ["sh", "-c", "uvicorn vista_api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
