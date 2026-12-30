# Design

## Context

`validate_profile` checks every model against one profile-level `auth_type`; `render_routes` writes that one credential into every route. Keys carry `models: ["*"]` and the agent tag, so more routes need no key change. The Gateway spend log already has `custom_llm_provider` and `api_base`; `fact_call` keeps only `raw_model`.

## Goals / Non-Goals

**Goals:** several credentials under one agent; a stored, queryable route per call.

**Non-Goals:** taking over legacy agents; automatic failover between routes; a route dimension in `fact_usage_daily` or in the global filter bar; routes for invoice or monitoring rows, which do not say which path was used.

## Decisions

- **Optional credential per model entry** (`auth_type`, `secret_ref`, `vertex_project`, `vertex_location`), inheriting from the profile. Alternative: several profiles per agent, rejected because profile, registry and key are all keyed by agent code.
- **The agent chooses the route by model name.** Alternative: one name plus a header and a Gateway hook, rejected: same result, more code to maintain.
- **Classify at load time** from `custom_llm_provider` and `api_base`: `vertex_ai`, or `gemini` with an `aiplatform.googleapis.com` base (Vertex express), is `vertex`; other `gemini` is `ai_studio`; otherwise the provider name; empty stays NULL. `api_base` is read for this only and not stored. Alternative: parse `raw_model`, rejected: express uses the `gemini/` prefix, and a failed call may hold only the alias, such as `gemini/dms-vertex`.
- **Report from `fact_call`**, source `gateway`, instead of widening the `fact_usage_daily` primary key.

## Risks / Trade-offs

- [One bad credential among several goes unnoticed] → verification calls one concrete model per credential and fails if any fails.
- [Old rows have no route] → backfill successful gateway rows only, from the `vertex_ai/` or `gemini/` prefix of the upstream name. This assumes no express route has been deployed; check before running.
- [Calls that bypass the Gateway, such as agent fallback, are missing] → the table is labelled "through Gateway only".

## Migration Plan

Apply the migration (one nullable column), deploy loader and backend, then the form. Rollback: revert the code; the column can stay. A profile that uses per-model credentials must be changed back before rolling back the worker.
