# Design

## Context

- The host worker renders `config.gateway.yaml`, writes `managed.env` and a compose override in `.local/connections/` (gitignored), recreates `litellm-1` then `litellm-2`, and restores a snapshot on failure.
- Managed routes carry `model`, `api_key`, `rpm`, `tpm`, `tags`. Profiles are validated against a strict field set.
- On the pinned image, API-key authentication works only through `gemini/`; `vertex_ai/` needs OAuth or a service account (measured 09/09/2026, noted in the committed Gateway config).

## Goals / Non-Goals

**Goals:** reuse the existing draft, preview, apply, verify and rollback flow for all three types.

**Non-Goals:** Vertex native request paths for agents; application default credentials (no key file); deleting old key files automatically; other multi-field providers (Azure, Bedrock); changing hand-written routes.

## Decisions

1. **Optional profile fields** `auth_type` (`vertex_express` | `vertex_sa`), `vertex_project`, `vertex_location`. `api_key` is represented by absence, so stored profiles and preview hashes do not change. Alternative, a data migration, buys nothing.
2. **Express = `gemini/` plus a constant `api_base`** `https://aiplatform.googleapis.com/v1/publishers/google`. A free URL field would let the Gateway send the key anywhere.
3. **Key files live in `.local/connections/vertex-keys/<reference>.json`**, same `KEY_MANAGED_*` naming, never overwritten. Not in `managed.env`: the value is JSON and environment variables show up in `docker inspect`. Because files are immutable, snapshots need not copy them.
4. **Mount the directory** read-only at `/app/vertex-keys` in both instances through the existing override, so new keys need no new mount. Routes set `vertex_credentials` to the file path.
5. **Rewrite the upload to the known service-account fields** after validation, so unexpected fields never reach the Gateway. Requiring `token_uri = https://oauth2.googleapis.com/token` and type `service_account` blocks credential types that read local files or call arbitrary URLs.
6. **Separate upload action** (`POST /secrets/vertex`, worker RPC `vertex-secret`); the existing secret action stays a single opaque string.
7. **Use LiteLLM's own reload schedule** (`POST /schedule/model_cost_map_reload?hours=24`), sent by a worker CLI command since the worker already holds the admin key. It is stored in the Gateway database and polled by each instance. Alternative, a separate fetch service: a new runtime and a second holder of the admin key, and it would still have to call LiteLLM.

## Risks / Trade-offs

- [The fork image cannot do `vertex_ai` with a key file] → task group 1 proves it before any UI work.
- [Catalog drops unprefixed Vertex entries, whose provider label is not routable] → accepted; prefixed `vertex_ai/...` entries remain, and `vertex_ai/*` covers the rest.
- [Express serves a different model set than the `gemini/` catalog] → verification calls one concrete model; the form states that the list is not guaranteed for express.
- [Cost of express routes uses `gemini/` prices] → compare one call in task 1 and record the difference.
- [Ledger does not recognise `vertex_ai/` model names] → check in task 5 before real traffic.
- [Prices change without review] → same source the Gateway already loads at every restart.
- [Container user cannot read a 0600 file] → confirmed in task 1; rollout verification fails closed.

## Migration Plan

Deploy backend, worker and web together; existing profiles need no change. Run the schedule command once per Gateway database. Rollback: restore the previous code and apply snapshot; delete the schedule with `DELETE /schedule/model_cost_map_reload`. Vertex profiles must be removed or switched to API key before rolling back code, because older code rejects the new fields.
