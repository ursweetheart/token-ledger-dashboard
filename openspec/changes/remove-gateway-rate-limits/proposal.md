# Proposal

## Why

Running the Gateway has shown that per-route RPM and TPM limits are not needed, and they add fields to fill in, values to keep consistent and a second source of 429 answers. Spend is already capped per virtual key.

## What Changes

- **BREAKING**: the Gateway no longer limits request or token rate. Only the key's budget and the provider's own quota remain.
- The connections tab drops the RPM and TPM fields.
- Profiles saved with those fields stay readable; the values are ignored and no longer rendered.
- The `rpm` and `tpm` lines leave the hand-written routes in `config.gateway.yaml`.

## Capabilities

### New Capabilities
<!-- none -->

### Modified Capabilities
- `gateway-connection-management`: routes carry no rate limit, and the change summary example no longer uses RPM.

## Impact

- `backend/connection_config.py`, `web/index.html`, `web/js/gateway-connections.js`
- `docker/gateway/config.gateway.yaml`
- `tests/connection_config_cases.py`, `tests/gateway-connections/browser_check.py`
- `docs/reference/onboard-a-new-agent.md`, `docs/reference/noi-agent-vao-gateway-hai-phia.md`
- `add-provider-routes-to-existing-agents` should follow this change.
- Unchanged: the 429 explanation on the dashboard (providers still enforce RPM and TPM), `config.bench.yaml` and the benchmark tools.
