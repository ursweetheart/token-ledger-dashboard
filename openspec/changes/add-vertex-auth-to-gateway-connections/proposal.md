# Proposal

## Why

The connection tab can only create API-key routes, so an agent that must run on Vertex needs a hand-edited route (express key) or cannot be connected at all (service account file). Separately, a long-running Gateway keeps the model and price list it loaded at startup, so new models are missing from the form and may be costed wrongly.

## What Changes

- The connection form gets an authentication type choice: **API key** (today's behaviour, default), **Vertex express**, **Vertex service account file**.
- Vertex express: same secret input; the worker adds the fixed Vertex express endpoint to the routes.
- Vertex service account: the secret input is replaced by a drag-and-drop / browse control for the JSON key file, plus project and location. The file is validated, stored on the worker host and mounted read-only into the Gateway instances.
- The Gateway reloads its model and price list every 24 hours, set once by an operator command. No new service.
- Agents are unaffected: they keep calling with a Gateway Virtual Key.

## Capabilities

### New Capabilities
- `gateway-connection-vertex-auth`: connecting an agent to Vertex by express key or service account file, including handling of the key file.
- `gateway-model-price-refresh`: keeping the running Gateway's model and price list current.

### Modified Capabilities
- `gateway-connection-providers`: the form may now name Vertex in its authentication choices and fields.

## Impact

- `backend/connection_config.py`, `backend/connection_worker.py`, `backend/connection_api.py`, `scripts/connection_worker.py`
- `web/index.html`, `web/js/gateway-connections.js`
- Worker state directory (`.local/connections/`) gains a `vertex-keys/` folder; the compose override gains a read-only mount.
- Gateway admin API: `POST /schedule/model_cost_map_reload`.
- Gateway-reported cost for Vertex routes depends on LiteLLM's price entries.
