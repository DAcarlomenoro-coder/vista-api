# Deploying vista-api

## Why this isn't a normal single-repo deploy

This API imports the VISTA Desktop (ESIP) domain packages
(`metadata/`, `profiles/`, `validation/`, `governance/`, `pipeline/`,
`models/`, `reporting/`, `ingestion/`, `services/`) directly at runtime via
`VISTA_DESKTOP_PATH` (see `vista_api/desktop_bootstrap.py`) -- it does not
vendor or copy that code into this repo, by design (`requirements.txt` even
pulls Desktop's own dependency list via a relative `-r ../.../requirements.txt`
so the two never drift apart). That means **the Desktop project must be
present on the same host, as a sibling directory, at both build and run
time.**

The Desktop project's `data/reference/esip_sales/` folder (the ESIP Sales
reference-data pack required for referential-integrity validation) is part
of that same tree, so it is bundled automatically whenever the Desktop
checkout is bundled -- no separate copy step is needed for it specifically.

## Recommended path: Docker

```bash
# Run from the parent directory containing BOTH `vista-api/` and
# `enterprise-sales-intelligence-platform-esip-you/` as siblings:
docker build -f vista-api/Dockerfile -t vista-api .
docker run -p 8000:8000 \
  -e ENVIRONMENT=production \
  -e CORS_ALLOW_ORIGINS='["https://your-vista-web-domain.vercel.app"]' \
  vista-api
```

On a PaaS with Docker support (Render, Fly.io, Railway, etc.), set:
- **Root / build context directory** to the parent folder containing both
  projects (not `vista-api/` itself).
- **Dockerfile path** to `vista-api/Dockerfile`.

Buildpack-style (non-Docker) PaaS deploys generally cannot see a sibling
directory outside the deployed git repo, so `Procfile` alone only works on a
host you provision yourself (a VM/VPS where you've checked out both repos
side by side and start the process directly) -- prefer Docker everywhere
else.

## Required environment variables

| Variable | Required in production | Notes |
|---|---|---|
| `ENVIRONMENT` | yes | Set to `production` -- also disables `/docs`, `/redoc`, `/openapi.json` (DEPLOY-001 item 15). |
| `VISTA_DESKTOP_PATH` | yes (unless using the Dockerfile, which sets it) | Absolute path to the Desktop checkout on the host. |
| `CORS_ALLOW_ORIGINS` | yes | JSON array of allowed origins, e.g. `["https://your-vista-web-domain.vercel.app"]`. The `http://localhost:3000` default must never reach production. |
| `SESSION_TTL_SECONDS`, `SESSION_HEADER_NAME`, `MAX_DATASET_UPLOAD_MB`, `DATASET_PREVIEW_ROW_LIMIT` | no | Safe defaults already documented in `.env.example`. |

## Operational constraint: single instance only

Sessions are held in an in-memory `SessionManager` (no database, no shared
cache) -- this is intentional (see `.env.example` / prior packages'
"temporary/session-only storage" requirement). It also means **this API
must run as exactly one process/instance**, no horizontal autoscaling and no
`uvicorn --workers N > 1`, or a session can be routed to a worker that never
saw it. Pick a hosting tier sized for one instance.

## Health check

`GET /health` returns `{"status": "ok", "environment": ..., "desktop_domain_importable": bool}`.
Point the host's health-check probe at this path; `desktop_domain_importable: false`
means `VISTA_DESKTOP_PATH` is missing or wrong on that host.

## Public API docs

Disabled automatically when `ENVIRONMENT=production` (item 15). Set
`ENVIRONMENT` to anything else locally to keep `/docs` available for
development.

## Optional demo-access layer (proposed, not implemented)

This is a public, unauthenticated demo with no persistent accounts. If a
lightweight gate is wanted before publishing the URL, the smallest safe
option is a single shared passphrase, not user accounts:

- Vercel's built-in **Password Protection** for the frontend deployment
  (zero code, configured in the Vercel project settings), and/or
- A single `DEMO_ACCESS_CODE` env var checked by one small FastAPI
  dependency against an `X-Demo-Access-Code` header (or a same-site cookie
  set once via a `/demo-login` form), applied to every router except
  `/health`.

Neither is implemented here -- propose and confirm before building either,
per DEPLOY-001 item 12.
