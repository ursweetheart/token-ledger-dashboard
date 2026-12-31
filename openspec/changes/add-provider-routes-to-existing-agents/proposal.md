# Proposal

## Why

Agents that were wired into the Gateway by hand, such as `dms-feedback`, are read-only in the connections tab. Giving one of them a second provider path (Vertex beside AI Studio) means editing YAML on the server. The admin wants to add that path from the screen, without touching the routes already serving traffic.

## What Changes

- The tab offers "add routes to an existing agent": choose the agent by name, see its current routes read-only, add routes with their own credential.
- Added routes carry the agent's tag, so usage stays on the same agent and is told apart by provider route.
- Only routes added here can be edited or removed. Hand-written routes are never changed.
- The page shows which of the agent's existing keys may call a new name, and can add the name to a key on request.
- Saving or applying added routes does not register the agent and does not block bulk data loading.

## Capabilities

### New Capabilities
- `gateway-agent-added-routes`: adding, editing and removing extra provider routes on an agent the tab does not own.

### Modified Capabilities
<!-- none: the rules for tab-owned profiles do not change -->

## Impact

- `backend/connection_config.py`, `backend/connection_worker.py`, `backend/connection_store.py`, `backend/connection_api.py`
- `db/gateway_registry.py` (`guard_legacy`)
- `web/index.html`, `web/js/gateway-connections.js`
- Builds on `add-multi-provider-routes-per-agent` (per-entry credential, `provider_route`).
- Not included: taking over an agent, editing hand-written routes, budgets or quota for such agents.
