# Build context MUST be the parent directory that contains BOTH this
# project (vista-api/) and the sibling VISTA Desktop checkout
# (enterprise-sales-intelligence-platform-esip-you/) -- e.g. run from that
# parent directory:
#
#   docker build -f vista-api/Dockerfile -t vista-api .
#
# This API imports the Desktop domain packages directly at runtime (see
# vista_api/desktop_bootstrap.py) -- it never vendors or copies them into
# this repo, so the image has to assemble both trees itself. See
# DEPLOYMENT.md for the full explanation and PaaS-specific notes.
FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    VISTA_DESKTOP_PATH=/app/enterprise-sales-intelligence-platform-esip-you

WORKDIR /app

COPY vista-api/ /app/vista-api/
COPY enterprise-sales-intelligence-platform-esip-you/ /app/enterprise-sales-intelligence-platform-esip-you/

# Drop dev-only cruft that may have been copied in (caches, VCS metadata)
# before installing -- keeps the image lean without needing a
# .dockerignore at the (shared, multi-project) build context root.
RUN find /app -type d \( -name "__pycache__" -o -name ".pytest_cache" -o -name ".ruff_cache" -o -name ".git" \) -prune -exec rm -rf {} + \
    && pip install --no-cache-dir -r /app/vista-api/requirements.txt

WORKDIR /app/vista-api

EXPOSE 8000

# $PORT is injected by most PaaS hosts; 8000 is the local-run fallback.
CMD ["sh", "-c", "uvicorn vista_api.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
