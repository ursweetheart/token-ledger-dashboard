# Tasks

## 1. Code

- [x] 1.1 Accept and discard `rpm`/`tpm` in profile validation and stop rendering them; verify with cases for a new and an old profile
- [x] 1.2 Remove the two fields from the tab and the change summary; verify in `tests/gateway-connections/browser_check.py` with a budget change

## 2. Gateway and documentation

- [x] 2.1 Remove the lines from hand-written routes in `config.gateway.yaml`; verify that the file parses and the diff only deletes `rpm`/`tpm`
- [x] 2.2 Update the two guides; verify that no instruction asks for either value

## 3. Behaviour

- [x] 3.1 On a local stack, send traffic to a name with two deployments and confirm both are used; record the result and the routing strategy kept
- [x] 3.2 List active keys that have no budget and hand the list to the admin

## Results (2026-12-30, local)

- 3.1: one instance of the pinned image, no Redis, two mocked deployments under one name, 60 requests: 30 / 30. `usage-based-routing-v2` is kept.
- 3.2: the local database holds one active key outside the admin UI, with a 1 USD budget; none without. The server was not checked.
