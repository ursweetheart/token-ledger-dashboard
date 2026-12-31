# Proposal

## Why

Gateway routes give models names of their own (`gemini-flash-lite`, `tap-flash-lite`), so an admin has to invent a name, agents have to learn it, and users see names that do not say which model runs. The reason for it was to change the upstream model without touching agents. That is no longer how the system is used: each agent chooses its model and changes it itself when a model is retired.

## What Changes

- An agent calls a model by its upstream name, `<provider>/<model>`, for every provider.
- The connections tab stops asking for a model alias; the route name is the upstream name.
- Each agent gets `<provider>/*` routes for the providers it uses, so a new model needs no Gateway change.
- **BREAKING** (last step, after agents have moved): hand-written alias routes are removed from the Gateway configuration.
- DMS offers upstream names only (separate repository).

## Capabilities

### New Capabilities
- `gateway-model-naming`: the name an agent sends, and how existing alias names are retired without breaking agents.

### Modified Capabilities
- `gateway-connection-providers`: a model entry no longer has a name separate from its upstream.

## Impact

- `backend/connection_config.py`, `web/index.html`, `web/js/gateway-connections.js`, their tests
- `docker/gateway/config.gateway.yaml` on each server, and virtual keys restricted to alias names
- `docs/reference/onboard-a-new-agent.md`, `noi-agent-vao-gateway-hai-phia.md`, `gateway-architecture-and-agent-integration.md`, `gateway-connection-management.md`
- Agent repositories (DMS, CRM, DMS TAP): the model name they send
- Builds on `add-multi-provider-routes-per-agent` and `add-provider-routes-to-existing-agents`.
