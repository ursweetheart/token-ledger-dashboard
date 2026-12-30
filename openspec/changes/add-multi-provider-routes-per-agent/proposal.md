# Proposal

## Why

A connection profile has one authentication type, so one agent cannot use Vertex (service account) and Google AI Studio (API key) with the same Virtual Key. DMS switches between the two at run time and today needs hand-written Gateway routes for that. The ledger also has no field saying which of the two a call took: the dashboard groups both under "Google".

## What Changes

- A model entry in a connection profile may carry its own authentication type and credential. An entry without one uses the profile's, so existing profiles do not change.
- One Virtual Key and one agent tag cover all entries of the profile.
- Verification proves every distinct credential in the profile, not only the first model.
- Each Gateway call in the ledger records its provider route: `vertex`, `ai_studio`, or another provider's name.
- The dashboard shows calls, tokens and cost per agent and provider route for the chosen date range.

## Capabilities

### New Capabilities
- `gateway-provider-route-tracking`: recording and reporting which provider route each Gateway call took.

### Modified Capabilities
- `gateway-connection-providers`: adds per-model credentials and per-credential verification.

## Impact

- `backend/connection_config.py`, `backend/connection_worker.py`, `web/index.html`, `web/js/gateway-connections.js`
- `db/load_gateway.py`, one new migration (`fact_call.provider_route`), `backend/store.py`, the Provider & Model tab
- Builds on `add-vertex-auth-to-gateway-connections` (not yet archived).
- Not included: taking over an existing agent such as `dms-feedback` from the tab. Until that exists, this serves new agent codes only.
