---
document: OASIOS Local REST API
version: 0.2.0
last_reviewed: 2026-12-09
applies_to: 0.2.x
---

# OASIOS Local REST API

The OASIOS API provides local, token-authenticated, read-only access to scenarios, signals, indicators, causal hypotheses, claims, signposts, and snapshots, plus a human-only review workflow and CSV/PDF exports.

## Authentication & Environment Variables

Tokens are read strictly from environment variables (never stored in the repository):

- `OASIOS_API_READER_TOKENS`: comma-separated tokens with `reader` role (read-only `GET` endpoints and exports).
- `OASIOS_API_REVIEWER_TOKENS`: comma-separated tokens with `reviewer` role (read endpoints plus `/api/v1/review/*`).
- `OASIOS_API_RATE_LIMIT_PER_MIN`: per-token sliding-window limit (default `120`).

Pass tokens via `Authorization: Bearer <token>` or `X-API-Key: <token>`.

## Read-Only Endpoints (`reader` or `reviewer`)

Every JSON response includes `epistemic_status`, `snapshot_id`, `provenance`, and `pagination` (`limit`, `offset`, `total`, `count`).

- `GET /api/v1/scenarios` — Scenarios (`generation_method`, `status`, `include_rejected=false`, `snapshot_id`, `limit`, `offset`). Excluded and rejected scenarios are hidden by default.
- `GET /api/v1/signals` — Signals (`source_name`, `classification`, `reviewed_only=true`, `limit`, `offset`). Full text (`description`, `content`) is redacted when `full_text_allowed = 0` in `source_registry`.
- `GET /api/v1/indicators` — World indicators with `adequacy_status` and `mdc_value` (`status`, `adequacy_status`, `limit`, `offset`).
- `GET /api/v1/hypotheses` — Causal hypotheses (`status`, `include_rejected=false`, `limit`, `offset`).
- `GET /api/v1/claims` — Pre-registered short-horizon claims (`status`, `assessed_by`, `limit`, `offset`).
- `GET /api/v1/signposts` — Signposts and `indicator_alignment` summary (`status`, `limit`, `offset`). Alignment is never labeled as probability or likelihood.
- `GET /api/v1/snapshots` — Corpus snapshots (`limit`, `offset`).

## Exports (`reader` or `reviewer`)

- `GET /api/v1/exports/scenarios.csv` — Scenario matrix CSV.
- `GET /api/v1/exports/signposts.csv` — Signpost report CSV with `indicator_alignment`.
- `GET /api/v1/exports/report.pdf` — Generated PDF report (`reviewed_only=true` by default).

## Review Workflow (`reviewer` only)

- `GET /api/v1/review/queue` — Pending items across `scenario`, `entity_mention`, `hypothesis`, and `trigger` (`item_type`, `include_rejected=false`, `limit`, `offset`).
- `POST /api/v1/review/{item_type}/{item_id}` — Record `approved`, `annotated`, or `rejected` with named `reviewer` and optional `annotation`. Rejected items are hidden by default and never deleted.

## Local Launch

```bash
export OASIOS_API_READER_TOKENS="read-token-here"
export OASIOS_API_REVIEWER_TOKENS="review-token-here"
python main.py api serve --host 127.0.0.1 --port 8000
```
