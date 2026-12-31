# Tasks

## 1. Profile and routes

- [x] 1.1 Accept the optional per-entry credential in `validate_profile` and use it in `render_routes`; verify with new cases in `tests/connection_config_cases.py`, including an old profile producing identical routes
- [x] 1.2 Check each entry's secret or key file at preview and count shared credentials per entry; verify with a worker case where one entry's reference is missing
- [x] 1.3 Verify one concrete model per distinct credential; verify with `tests/connection_rollout_cases.py` where one of two credentials fails

## 2. Form

- [x] 2.1 Give each added model row its own authentication type and credential fields, and include them in the change summary; verify in `tests/gateway-connections/browser_check.py`
- [ ] 2.2 Document the two-route setup in `docs/reference/gateway-connection-management.md`; verify by following it on a local stack

## 3. Route in the ledger

- [x] 3.1 Add migration 019 (`fact_call.provider_route`, backfill per design.md); verify on a database copy that only successful gateway rows are filled
- [x] 3.2 Classify the route in `db/load_gateway.py`; verify with cases for Vertex service account, Vertex express, AI Studio, another provider and a call with no provider

## 4. Report

- [x] 4.1 Return the per-agent, per-route totals from `backend/store.py`; verify they add up to the agent's Gateway total in `fact_call`
- [x] 4.2 Show the table in the Provider & Model tab with the date and agent filters; verify in the browser

## 5. End to end

- [ ] 5.1 On a local stack, apply a new agent with a Vertex and an AI Studio entry, call both with one key, and verify both routes appear separately on the dashboard
